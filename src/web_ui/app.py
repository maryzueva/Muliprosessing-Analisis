"""Loopback-only HTTP adapter; each thread owns its SQLite connection."""
from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from urllib.parse import urlsplit
from uuid import uuid4

import numpy as np
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from audio_contracts import FileJob
from batch_proc import iter_batch
from result_store import ResultStore
from signal_proc import FilterConfig
from .auth import configure_auth


def create_app(data_dir: str | Path = ".mlt-web") -> Flask:
    app = Flask(__name__, static_url_path="/static")
    app.config.update(MAX_CONTENT_LENGTH=64 * 1024 * 1024,
                      MAX_FORM_MEMORY_SIZE=100_000, MAX_FORM_PARTS=64,
                      TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"])
    public_origin = os.environ.get("MLT_PUBLIC_ORIGIN")
    if public_origin:
        public_url = urlsplit(public_origin)
        if (public_url.scheme != "https" or not public_url.hostname
                or public_url.netloc != public_url.hostname
                or public_url.path or public_url.query or public_url.fragment):
            raise ValueError("MLT_PUBLIC_ORIGIN must be an HTTPS origin without a path")
        app.config["TRUSTED_HOSTS"] = [public_url.hostname]
    root = Path(data_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    database = root / "history.sqlite3"
    with ResultStore(database):
        pass
    state_lock, run_lock = Lock(), Lock()
    live: dict[str, dict] = {}
    identity, protected = configure_auth(app)

    @app.before_request
    def local_only():
        if not public_origin and request.remote_addr not in ("127.0.0.1", "::1"):
            return jsonify(error="Доступ дозволено лише з цього комп’ютера."), 403
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            # Non-browser clients may omit Origin for login or with a valid token.
            if origin is None and (request.endpoint in ("login", "update_run", "delete_run")
                                   or identity() is not None):
                return None
            expected = urlsplit(public_origin or request.host_url)
            supplied = urlsplit(origin or "")
            if (supplied.scheme, supplied.netloc) != (expected.scheme, expected.netloc):
                return jsonify(error="Запит має походити з локального вебінтерфейсу."), 403

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'")
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=("Обсяг завантаження перевищує 64 MiB."
                              if error.code == 413 else error.description)), error.code

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    def run_analysis(run_id, jobs, workers, config, temporary):
        def progress(snapshot):
            with state_lock:
                live[run_id]["workers"] = list(snapshot)
        try:
            with ResultStore(database) as store:
                try:
                    with closing(iter_batch(jobs, worker_count=workers,
                                 filter_config=config, on_progress=progress)) as outcomes:
                        for outcome in outcomes:
                            store.save_result(run_id, outcome)
                    store.finish_run(run_id)
                except Exception:
                    app.logger.exception("Analysis run failed: %s", run_id)
                    store.finish_run(run_id, error_message="Не вдалося завершити обробку. Перевірте журнал сервера.")
        finally:
            with state_lock:
                for worker in live[run_id]["workers"]:
                    worker.update(state="stopped", source_id=None, source_name=None)
            try:
                temporary.cleanup()
            finally:
                run_lock.release()

    @app.post("/api/runs")
    def start():
        uploads = request.files.getlist("files")
        if not uploads or len(uploads) > 32 or any(not f.filename for f in uploads):
            return jsonify(error="Виберіть від 1 до 32 WAV-файлів."), 400
        if any(Path(f.filename).suffix.lower() != ".wav" for f in uploads):
            return jsonify(error="Дозволено лише файли з розширенням .wav."), 400
        try:
            workers = int(request.form.get("workers", "2"))
            if not 1 <= workers <= 4:
                raise ValueError
            kind = request.form.get("filter", "none")
            if kind not in ("none", "lowpass", "highpass"):
                raise ValueError
            config = None if kind == "none" else FilterConfig(kind, float(request.form.get("cutoff", "1000")))
        except (TypeError, ValueError):
            return jsonify(error="Перевірте кількість процесів (1–4) та параметри фільтра."), 400
        if not run_lock.acquire(blocking=False):
            return jsonify(error="Дочекайтеся завершення поточного запуску."), 409
        temporary = None
        run_id = None
        try:
            temporary = TemporaryDirectory(prefix="upload-", dir=root)
            jobs = []
            for upload in uploads:
                source_id = uuid4().hex
                path = Path(temporary.name) / (source_id + ".wav")
                upload.save(path)
                name = upload.filename.replace("\\", "/").rsplit("/", 1)[-1]
                jobs.append(FileJob(source_id, path, name))
            with ResultStore(database) as store:
                run_id = store.create_run(expected_count=len(jobs), worker_count=workers, filter_config=config)
            with state_lock:
                # Completed runs remain in SQLite; only active assignment state is kept here.
                live.clear()
                live[run_id] = {"workers": [], "files": [
                    {"source_id": job.source_id, "source_name": job.source_name} for job in jobs]}
            thread = Thread(target=run_analysis, args=(run_id, jobs, workers, config, temporary), daemon=True)
            thread.start()
        except Exception:
            try:
                if temporary is not None:
                    temporary.cleanup()
            finally:
                run_lock.release()
            if run_id is not None:
                with ResultStore(database) as store:
                    store.finish_run(run_id, error_message="Не вдалося запустити обробку.")
            raise
        return jsonify(run_id=run_id), 202

    @app.get("/api/runs")
    def history():
        with state_lock:
            active_run_id = next(iter(live), None) if run_lock.locked() else None
        with ResultStore(database) as store:
            return jsonify(runs=store.list_runs(limit=50), active_run_id=active_run_id)

    @app.get("/history")
    def history_page():
        with ResultStore(database) as store:
            runs = store.list_runs(limit=50)
            results = {run["run_id"]: store.list_results(run["run_id"]) for run in runs}
        return render_template("history.html", runs=runs, results=results)

    @app.get("/api/runs/<run_id>")
    def run_detail(run_id):
        # Read the live state first so completion cannot pair an older
        # "running" database row with an already released run lock.
        with state_lock:
            active = run_lock.locked() and run_id in live
            snapshot = live.get(run_id, {"workers": [], "files": []})
            workers = [dict(w) for w in snapshot["workers"]]
            files = [dict(f) for f in snapshot["files"]]
        try:
            with ResultStore(database) as store:
                run = store.get_run(run_id)
                results = store.list_results(run_id)
        except KeyError:
            return jsonify(error="Запуск не знайдено."), 404
        for result in results:
            result.pop("source_path", None)
            result.pop("artifact_name", None)
        return jsonify(run=run, results=results, workers=workers, files=files, active=active)

    @app.get("/api/results/<int:result_id>")
    def result_detail(result_id):
        try:
            with ResultStore(database) as store:
                result = store.load_result(result_id)
        except KeyError:
            return jsonify(error="Результат не знайдено."), 404
        except (OSError, ValueError):
            return jsonify(error="Не вдалося прочитати збережений спектр."), 500
        packet = result.packet
        if packet is None:
            return jsonify(source_id=result.source_id, source_name=result.error.source_name,
                           status="failed", error=result.error.message, error_code=result.error.error_code)
        frequencies = packet.spectrum.frequencies_hz
        # Keep local extrema and peak bins instead of truncating the high-frequency range.
        channels = []
        for channel, peaks in enumerate(packet.peaks_by_channel):
            amplitudes = packet.spectrum.amplitudes[:, channel]
            indices = {0, len(frequencies) - 1}
            for bucket in np.array_split(np.arange(len(frequencies)), min(800, len(frequencies))):
                indices.add(int(bucket[np.argmax(amplitudes[bucket])]))
                indices.add(int(bucket[np.argmin(amplitudes[bucket])]))
            for peak in peaks:
                indices.add(int(np.argmin(abs(frequencies - peak.frequency_hz))))
            ordered = sorted(indices)
            channels.append({"channel_index": channel,
                             "points": [[float(frequencies[i]), float(amplitudes[i])] for i in ordered],
                             "peaks": [{"frequency_hz": p.frequency_hz, "amplitude": p.amplitude} for p in peaks]})
        return jsonify(status="succeeded", source_id=packet.source_id, source_name=packet.source_name,
                       duration_seconds=packet.duration_seconds, sample_rate_hz=packet.sample_rate_hz,
                       channel_count=packet.channel_count, frame_count=packet.frame_count,
                       filter=None if packet.filter_config is None else {
                           "kind": packet.filter_config.kind, "cutoff_hz": packet.filter_config.cutoff_hz,
                           "order": packet.filter_config.order},
                       bin_width_hz=packet.spectrum.bin_width_hz, spectrum_bin_count=len(frequencies),
                       channels=channels)

    @app.get("/results/<int:result_id>")
    def result_page(result_id):
        response = app.make_response(result_detail(result_id))
        data = response.get_json()
        if response.status_code != 200:
            return render_template("result.html", result=None, error=data["error"]), response.status_code
        if data["status"] == "succeeded":
            for channel in data["channels"]:
                maximum = max((point[1] for point in channel["points"]), default=0) or 1
                channel["svg_points"] = " ".join(
                    f"{50 + frequency / (data['sample_rate_hz'] / 2) * 800:.2f},{210 - amplitude / maximum * 180:.2f}"
                    for frequency, amplitude in channel["points"]
                )
        return render_template("result.html", result=data, error=None)

    @app.patch("/api/runs/<run_id>")
    @protected
    def update_run(run_id):
        data = request.get_json()
        try:
            with ResultStore(database) as store:
                run = store.update_run(run_id, data)
        except KeyError:
            return jsonify(error="Запуск не знайдено."), 404
        except ValueError as error:
            return jsonify(error=str(error)), 400
        return jsonify(run=run)

    @app.delete("/api/runs/<run_id>")
    @protected
    def delete_run(run_id):
        if not run_lock.acquire(blocking=False):
            return jsonify(error="Дочекайтеся завершення поточного запуску."), 409
        try:
            with ResultStore(database) as store:
                store.delete_run(run_id)
        except KeyError:
            return jsonify(error="Запуск не знайдено."), 404
        except ValueError as error:
            return jsonify(error=str(error)), 409
        finally:
            run_lock.release()
        with state_lock:
            live.pop(run_id, None)
        return "", 204
    return app

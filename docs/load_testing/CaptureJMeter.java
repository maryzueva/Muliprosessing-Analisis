/* Capture the real JMeter GUI after loading real per-page JTL files.
 * No load generation and no hand-drawn graphs or substituted metrics.
 */
import java.awt.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import javax.swing.*;
import javax.swing.tree.TreePath;
import org.apache.jmeter.JMeter;
import org.apache.jmeter.gui.*;
import org.apache.jmeter.gui.tree.*;
import org.apache.jmeter.reporters.ResultCollector;
import org.apache.jmeter.testelement.TestElement;
import org.apache.jmeter.visualizers.GraphVisualizer;

public class CaptureJMeter {
    static GuiPackage gui;
    static Robot robot;
    static Path output;

    static void fonts(Component component) {
        if(component.getFont()!=null)component.setFont(component.getFont().deriveFont(14f));
        if(component instanceof Container)
            for(Component child:((Container)component).getComponents())fonts(child);
    }

    static JComponent show(JMeterTreeNode node) throws Exception {
        JComponent[] panel = new JComponent[1];
        SwingUtilities.invokeAndWait(() -> {
            gui.getMainFrame().getTree().setSelectionPath(new TreePath(node.getPath()));
            gui.getMainFrame().getTree().scrollPathToVisible(new TreePath(node.getPath()));
            JMeterGUIComponent component=gui.getGui(node.getTestElement());
            component.configure(node.getTestElement());
            panel[0]=(JComponent)component;
            fonts(panel[0]);
            gui.getMainFrame().setMainPanel(panel[0]);
            gui.getMainFrame().validate();

        });
        robot.waitForIdle();
        return panel[0];
    }

    static void checks(Component component) {
        if(component instanceof JCheckBox) {
            JCheckBox box=(JCheckBox)component;
            String label=box.getText();
            if(Arrays.asList("Data","Average","Median","Deviation","Throughput").contains(label))
                box.setSelected(label.equals("Deviation") || label.equals("Throughput"));
        }
        if(component instanceof Container)
            for(Component child:((Container)component).getComponents())checks(child);
    }

    static void capture(JComponent component,String filename) throws Exception {
        robot.waitForIdle();
        robot.delay(350);
        Rectangle[] bounds=new Rectangle[1];
        SwingUtilities.invokeAndWait(() -> {
            Point point=component.getLocationOnScreen();
            Rectangle available=gui.getMainFrame().getGraphicsConfiguration().getBounds();
            bounds[0]=new Rectangle(point.x,point.y,component.getWidth(),component.getHeight()).intersection(available);
        });
        Rectangle area=bounds[0];
        Point frameOrigin=gui.getMainFrame().getLocationOnScreen();
        Process finder=new ProcessBuilder("/tmp/kp4-jmeter-window-info",Long.toString(ProcessHandle.current().pid())).start();
        String[] geometry=new String(finder.getInputStream().readAllBytes()).trim().split("\\s+");
        if(finder.waitFor()!=0 || geometry.length!=5)throw new IOException("Own JMeter window not found");
        area=area.intersection(new Rectangle(frameOrigin.x,frameOrigin.y,
            Integer.parseInt(geometry[3]),Integer.parseInt(geometry[4])));
        System.out.println("GEOMETRY "+filename+" area="+area+" frameOrigin="+frameOrigin+" window="+Arrays.toString(geometry));
        String file=output.resolve(filename).toString();
        Process screenshot=new ProcessBuilder("/usr/sbin/screencapture","-x","-o","-l"+geometry[0],file).start();
        if(!screenshot.waitFor(10,java.util.concurrent.TimeUnit.SECONDS) || screenshot.exitValue()!=0)
            throw new IOException("Window screenshot failed for "+filename);
        Path python=output.getParent().getParent().getParent().resolve(".venv/bin/python");
        String crop="from PIL import Image;import sys;im=Image.open(sys.argv[1]);x,y,w,h,fw=map(int,sys.argv[2:]);s=im.width/fw;b=(round(x*s),round(y*s),round((x+w)*s),round((y+h)*s));assert b[0]>=0 and b[1]>=0 and b[2]<=im.width and b[3]<=im.height;im.crop(b).save(sys.argv[1])";
        Process clipped=new ProcessBuilder(python.toString(),"-c",crop,file,
            Integer.toString(area.x-frameOrigin.x),Integer.toString(area.y-frameOrigin.y),
            Integer.toString(area.width),Integer.toString(area.height),geometry[3]).inheritIO().start();
        if(clipped.waitFor()!=0)throw new IOException("Own-panel crop failed for "+filename);
        System.out.println("CAPTURE "+filename+" "+bounds[0]);
    }

    public static void main(String[] args) throws Exception {
        String home=args[0];Path directory=Paths.get(args[1]).toAbsolutePath();
        output=directory.resolve("screenshots");Files.createDirectories(output);
        System.setProperty("apple.awt.application.name","Apache JMeter");
        new JMeter().start(new String[]{"-d",home,"-p",home+"/bin/jmeter.properties",
            "-t",directory.resolve("test-plan.jmx").toString(),"-j",directory.resolve("results/gui.log").toString(),"-Jlanguage=en"});
        gui=GuiPackage.getInstance();
        if(gui==null)throw new IllegalStateException("Native JMeter GUI did not initialize");
        robot=new Robot();
        boolean loaded=false;
        for(int attempt=0;attempt<300;attempt++) {
            int[] count=new int[1];
            SwingUtilities.invokeAndWait(() -> count[0]=gui.getTreeModel().getNodesOfType(ResultCollector.class).size());
            if(count[0]==21){loaded=true;break;}
            Thread.sleep(100);
        }
        if(!loaded)throw new IllegalStateException("Full21-listener JMX did not load");
        SwingUtilities.invokeAndWait(() -> {
            for(String key:new String[]{"Label.font","TextField.font","TextArea.font","CheckBox.font","Button.font","ComboBox.font","TitledBorder.font"})
                UIManager.put(key,new javax.swing.plaf.FontUIResource("Dialog",Font.PLAIN,14));
            gui.getMainFrame().setBounds(10,30,1240,740);
            gui.getMainFrame().getTree().setFont(new Font("Dialog",Font.PLAIN,14));
            gui.getMainFrame().setVisible(true);
        });
        for(JMeterTreeNode node:gui.getTreeModel().getNodesOfType(org.apache.jmeter.threads.ThreadGroup.class)) {
            JComponent component=show(node);
            capture(component,"thread-"+node.getName()+".png");
        }
        StringBuilder metrics=new StringBuilder("graph\tsamples\taverage_ms\tdeviation_ms\tthroughput_per_minute\tmedian_ms\n");
        for(JMeterTreeNode node:gui.getTreeModel().getNodesOfType(ResultCollector.class)) {
            if(!node.getName().startsWith("Graph "))continue;
            String id=node.getName().substring(6).replace('/','_');
            Path csv=directory.resolve("results/"+id+".jtl");
            if(!Files.isRegularFile(csv))throw new FileNotFoundException(csv.toString());
            GraphVisualizer graph=(GraphVisualizer)show(node);
            ResultCollector collector=(ResultCollector)node.getTestElement();
            collector.setFilename(csv.toString());
            collector.setListener(graph);
            SwingUtilities.invokeAndWait(() -> {
                graph.configure(collector);
                graph.clearData();
                graph.setBorder(javax.swing.BorderFactory.createEmptyBorder(10,10,45,10));
                checks(graph);
            });
            collector.loadExistingFile();
            robot.waitForIdle();
            capture(graph,"graph-"+id+".png");
            metrics.append(id);
            for(String fieldName:new String[]{"noSamplesField","averageField","deviationField","throughputField","medianField"}) {
                java.lang.reflect.Field field=GraphVisualizer.class.getDeclaredField(fieldName);
                field.setAccessible(true);
                metrics.append('\t').append(((JTextField)field.get(graph)).getText());
            }
            metrics.append('\n');
        }
        Files.writeString(directory.resolve("native-graph-metrics.tsv"),metrics.toString());
        capture(gui.getMainFrame().getRootPane(),"test-plan-overview.png");
        System.out.println("DONE: genuine JMeter Graph Results/Thread Group screenshots; GUI remains open.");
    }
}

"""Build native JMeter plans; GUI listeners are disabled in measurement plans."""
from pathlib import Path
import json
import xml.etree.ElementTree as E

HERE=Path(__file__).resolve().parent
CASES=[
 {'name':'control_1','users':1,'ramp':1,'loops':20,'port':8020,'model':'control'},
 {'name':'load_10','users':10,'ramp':1,'loops':1,'port':8020,'model':'load'},
 {'name':'load_100','users':100,'ramp':3,'loops':1,'port':8020,'model':'load'},
 {'name':'load_1000','users':1000,'ramp':15,'loops':1,'port':8020,'model':'load'},
 {'name':'load_10000','users':10000,'ramp':120,'loops':1,'port':8020,'model':'load'},
 {'name':'stress_500','users':500,'ramp':1,'loops':2,'port':8020,'model':'stress'},
 {'name':'volume_100','users':100,'ramp':3,'loops':1,'port':8021,'model':'volume'},
]
PAGES=[('homepage','/'),('history','/history'),('result','/results/1')]

def prop(parent,name,value,kind='stringProp'):
 e=E.SubElement(parent,kind,{'name':name});e.text=str(value).lower() if isinstance(value,bool) else str(value);return e

def element(parent,tag,name,gui,cls=None,enabled=True):
 el=E.SubElement(parent,tag,{'guiclass':gui,'testclass':cls or tag,'testname':name,'enabled':str(enabled).lower()})
 tree=E.SubElement(parent,'hashTree');return el,tree

def make(cases,filename,gui):
 root=E.Element('jmeterTestPlan',{'version':'1.2','properties':'5.0','jmeter':'5.6.3'})
 tree=E.SubElement(root,'hashTree')
 plan,pt=element(tree,'TestPlan','MLT local HTML · JMeter','TestPlanGui')
 prop(plan,'TestPlan.comments','Three genuine HTML pages; local educational data. Sequential groups; VU totals differ from peak active concurrency.')
 for key,value in [('TestPlan.functional_mode',False),('TestPlan.serialize_threadgroups',True),('TestPlan.tearDown_on_shutdown',True)]:prop(plan,key,value,'boolProp')
 args=E.SubElement(plan,'elementProp',{'name':'TestPlan.user_defined_variables','elementType':'Arguments','guiclass':'ArgumentsPanel','testclass':'Arguments','enabled':'true'})
 E.SubElement(args,'collectionProp',{'name':'Arguments.arguments'})
 for case in cases:
  group,gt=element(pt,'ThreadGroup',case['name'],'ThreadGroupGui')
  prop(group,'ThreadGroup.on_sample_error','continue')
  loops=E.SubElement(group,'elementProp',{'name':'ThreadGroup.main_controller','elementType':'LoopController','guiclass':'LoopControlPanel','testclass':'LoopController','enabled':'true'})
  prop(loops,'LoopController.continue_forever',False,'boolProp');prop(loops,'LoopController.loops',case['loops'])
  for key,value in [('ThreadGroup.num_threads',case['users']),('ThreadGroup.ramp_time',case['ramp'])]:prop(group,key,value)
  for key,value in [('ThreadGroup.scheduler',False),('ThreadGroup.same_user_on_next_iteration',True),('ThreadGroup.delayedStart',True)]:prop(group,key,value,'boolProp')
  prop(group,'ThreadGroup.comments',f"{case['model']}; loops={case['loops']}; delayed native-thread creation; compare JTL allThreads with configured VUs.")
  defaults,_=element(gt,'ConfigTestElement','HTTP Request Defaults · 127.0.0.1','HttpDefaultsGui','ConfigTestElement')
  default_args=E.SubElement(defaults,'elementProp',{'name':'HTTPsampler.Arguments','elementType':'Arguments','guiclass':'HTTPArgumentsPanel','testclass':'Arguments','enabled':'true'})
  E.SubElement(default_args,'collectionProp',{'name':'Arguments.arguments'})
  for key,value in [('HTTPSampler.domain','127.0.0.1'),('HTTPSampler.port',case['port']),('HTTPSampler.protocol','http'),('HTTPSampler.implementation','HttpClient4'),('HTTPSampler.connect_timeout',2000),('HTTPSampler.response_timeout',5000)]:prop(defaults,key,value)
  for page,path in PAGES:
   _,ct=element(gt,'GenericController',page,'LogicControllerGui')
   sampler,st=element(ct,'HTTPSamplerProxy',case['name']+'/'+page,'HttpTestSampleGui')
   arg=E.SubElement(sampler,'elementProp',{'name':'HTTPsampler.Arguments','elementType':'Arguments','guiclass':'HTTPArgumentsPanel','testclass':'Arguments','enabled':'true'})
   E.SubElement(arg,'collectionProp',{'name':'Arguments.arguments'})
   for key,value in [('HTTPSampler.path',path),('HTTPSampler.method','GET')]:prop(sampler,key,value)
   for key,value in [('HTTPSampler.follow_redirects',True),('HTTPSampler.auto_redirects',False),('HTTPSampler.use_keepalive',True),('HTTPSampler.DO_MULTIPART_POST',False),('HTTPSampler.image_parser',False)]:prop(sampler,key,value,'boolProp')
   assertion,_=element(st,'ResponseAssertion','HTTP 200','AssertionGui')
   strings=E.SubElement(assertion,'collectionProp',{'name':'Asserion.test_strings'});prop(strings,'0','200')
   prop(assertion,'Assertion.test_field','Assertion.response_code');prop(assertion,'Assertion.test_type',8,'intProp')
   prop(assertion,'Assertion.assume_success',False,'boolProp')
   graph,_=element(ct,'ResultCollector','Graph '+case['name']+'/'+page,'GraphVisualizer',enabled=gui)
   prop(graph,'ResultCollector.error_logging',False,'boolProp');prop(graph,'filename','')
 E.indent(root,space='  ')
 E.ElementTree(root).write(filename,encoding='UTF-8',xml_declaration=True)


if __name__=='__main__':
 (HERE/'plans').mkdir(exist_ok=True)
 make(CASES,HERE/'test-plan.jmx',True)
 for case in CASES:make([case],HERE/'plans'/(case['name']+'.jmx'),False)
 make([dict(CASES[0],name='smoke',users=1,ramp=1,loops=1)],HERE/'plans/smoke.jmx',False)
 (HERE/'cases.json').write_text(json.dumps({'cases':CASES,'pages':PAGES},indent=2)+'\n')
 print(f'Native JMX: {len(CASES)} groups, {len(CASES)*len(PAGES)} Graph Results; CLI listeners disabled.')

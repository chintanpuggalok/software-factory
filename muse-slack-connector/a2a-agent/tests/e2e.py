#!/usr/bin/env python3
import json, os, sys, uuid
import httpx
BASE=os.getenv('A2A_BASE_URL','http://127.0.0.1:8765'); PEER=os.getenv('A2A_PEER_URL','http://127.0.0.1:8766')
TOKEN=os.environ['A2A_BEARER_TOKEN']; H={'Authorization':f'Bearer {TOKEN}','X-Agent-ID':'local-test-agent','A2A-Version':'1.0','Content-Type':'application/a2a+json'}
def send(http, objective, mid=None, task=None, ctx=None, data=None):
    body={'message':{'messageId':mid or str(uuid.uuid4()),'contextId':ctx or str(uuid.uuid4()),'role':'ROLE_USER',
      'parts':[{'text':objective},{'data':data or {'objective':objective,'skill':'task-handoff'},'mediaType':'application/json'}],
      'metadata':{'originating_agent':'local-test-agent','skill':'task-handoff','delegation_depth':0}},
      'configuration':{'acceptedOutputModes':['application/json','text/plain'],'returnImmediately':False}}
    if task: body['message']['taskId']=task
    r=http.post(f'{BASE}/message:send',headers=H,json=body); r.raise_for_status(); return r.json()
def task_of(x): return x.get('task') or x
with httpx.Client(timeout=30, trust_env=False) as http:
    card=http.get(f'{BASE}/.well-known/agent-card.json').json(); assert card['supportedInterfaces'][0]['protocolBinding']=='HTTP+JSON'
    peer=http.get(f'{PEER}/.well-known/agent-card.json').json(); assert peer['name']=='Peer Test Agent'
    unauth=http.post(f'{BASE}/message:send',headers={'A2A-Version':'1.0'},json={'message':{'messageId':'x','role':'ROLE_USER','parts':[{'text':'hi'}]}})
    assert unauth.status_code==401, unauth.text
    reg=http.post(f'{BASE}/registry/agents',headers=H,json={'card_url':f'{PEER}/.well-known/agent-card.json'}); reg.raise_for_status()
    print('registered',reg.json())
    mid=str(uuid.uuid4()); first=task_of(send(http,'Summarise interoperability benefits. Context matters.',mid=mid))
    assert first['status']['state']=='TASK_STATE_COMPLETED', first
    dup=task_of(send(http,'Summarise interoperability benefits. Context matters.',mid=mid))
    assert 'Duplicate message recognised' in json.dumps(dup), dup
    delegated=task_of(send(http,'Peer should analyse this delegated handoff.',data={'objective':'Peer should analyse this delegated handoff.','skill':'task-handoff','delegate_to':'Peer Test Agent','constraints':['preserve context'],'expected_deliverables':['structured result']}))
    assert delegated['status']['state']=='TASK_STATE_COMPLETED' and 'delegated_to' in json.dumps(delegated), delegated
    empty=task_of(send(http,'',data={'objective':'','skill':'task-handoff'}))
    assert empty['status']['state']=='TASK_STATE_INPUT_REQUIRED', empty
    follow=task_of(send(http,'Now analyse the follow-up objective.',task=empty['id'],ctx=empty['contextId']))
    assert follow['status']['state']=='TASK_STATE_COMPLETED', follow
    got=http.get(f"{BASE}/tasks/{first['id']}?historyLength=10",headers=H); got.raise_for_status()
    assert got.json()['id']==first['id']
    listed=http.get(f'{BASE}/tasks?pageSize=20&historyLength=2',headers=H); listed.raise_for_status(); assert listed.json().get('tasks')
    # Streaming endpoint (SSE) returns task lifecycle events.
    with http.stream('POST',f'{BASE}/message:stream',headers=H,json={'message':{'messageId':str(uuid.uuid4()),'role':'ROLE_USER','parts':[{'text':'Stream this analysis.'}]},'configuration':{'acceptedOutputModes':['text/plain']}}) as r:
        r.raise_for_status(); stream=''.join(r.iter_text())
    assert 'TASK_STATE_COMPLETED' in stream, stream[:1000]
    cancellable=task_of(send(http,'',data={'objective':'','skill':'task-handoff'}))
    cancelled=http.post(f"{BASE}/tasks/{cancellable['id']}:cancel",headers=H,json={}); cancelled.raise_for_status()
    assert cancelled.json()['status']['state']=='TASK_STATE_CANCELED', cancelled.text
    push=http.post(f"{BASE}/tasks/{first['id']}/pushNotificationConfigs",headers=H,json={'url':'https://example.com/a2a-webhook','token':'test-webhook-token'})
    assert push.status_code in (200,201), push.text
    print(json.dumps({'ok':True,'cancelled_task':cancellable['id'],'push_config_status':push.status_code,'primary_task':first['id'],'delegated_task':delegated['id'],'followup_task':follow['id'],'unauthorized_status':401,'stream_completed':True},indent=2))

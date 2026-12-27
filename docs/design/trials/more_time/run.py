import json,glob,os,subprocess,time
h=os.path.expanduser('~/'); N=h+'bench_lost/new'; W=h+'bench_long/out'; os.makedirs(W,exist_ok=True); PY=h+'routed/.work/mamba/envs/pcbroute/bin/python'; C=h+'routed/.work/corpus/'
man={e['slug']:C+e['slug']+'/'+e['local_pcb'] for e in json.load(open(C+'manifest.json'))}
for s in ('zynq-som-pinguz','cm4-baseboard','moteus-r5','ottercast-audio-v2','twistedfields-rp2040-base','machdyne-sechzig-mx2'):
    for b in (300,1800):
        o=f'{W}/{s}-{b}'
        if os.path.exists(o+'.done'): continue
        t=time.time()
        with open(o+'.log','w') as f:
            try: c=subprocess.run([PY,'-P',h+'bench_loose/trial.py','child',N,'1',man[s],o,str(b)],stdout=f,stderr=subprocess.STDOUT,timeout=2*b+1500,env={**os.environ,'PYTHONPATH':f'{N}/site:{N}'}).returncode
            except subprocess.TimeoutExpired: c='timeout'
        row=dict(board=s,budget=b,code=c,wall=round(time.time()-t))
        try:
            q=json.load(open(o+'/report.json')); row.update(open=len(q['open_connections']),conn=q['connections'],err=q['kicad_drc']['routing_errors'],why=q['open_reasons'].get('kicad_by_category'),search=q['seconds'])
        except Exception as e: row['error']=repr(e)
        open(W+'/rows.jsonl','a').write(json.dumps(row)+'\n'); open(o+'.done','w').write('')
open(W+'/DONE','w').write('done')

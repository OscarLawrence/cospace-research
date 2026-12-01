"""Stable JSON CLI. Run from the KOS project directory: python -m kos --help."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from .create import add_create_parser, create
from .store import Store, KosError, atom, canonical, KINDS
from .snapshot import VERSION as SNAPSHOT_VERSION

def parser():
    p=argparse.ArgumentParser(prog='kos'); p.add_argument('--root',default=os.getenv('KOS_ROOT','knowledge'))
    s=p.add_subparsers(dest='cmd',required=True)
    s.add_parser('validate'); s.add_parser('backlog')
    for name in ('show','history','context'):
        x=s.add_parser(name); x.add_argument('id')
        if name in ('show','context'): x.add_argument('--revision',type=int)
        if name=='context':
            x.add_argument('--depth',type=int,default=1); x.add_argument('--limit',type=int,default=30)
            x.add_argument('--at',help='filter links by validity at an explicit offset-aware timestamp')
    x=s.add_parser('search'); x.add_argument('query',nargs='?',default=''); x.add_argument('--kind',choices=sorted(KINDS)); x.add_argument('--limit',type=int,default=20)
    x=s.add_parser('add'); x.add_argument('file',help='complete atom JSON or - for stdin')
    add_create_parser(s)
    x=s.add_parser('revise'); x.add_argument('id'); x.add_argument('file',help='JSON merge at top level; replace nested objects'); x.add_argument('--expect',required=True,type=int); x.add_argument('--author',required=True)
    for name in ('start','block','finish'):
        x=s.add_parser(name); x.add_argument('id'); x.add_argument('--expect',required=True,type=int); x.add_argument('--author',required=True)
        if name=='block': x.add_argument('--reason',required=True)
        if name=='finish':
            x.add_argument('--evidence',required=True); x.add_argument('--review',required=True); x.add_argument('--feedback',required=True)
    x=s.add_parser('verify',help='run an explicit local argv, save observed exit code and output as evidence'); x.add_argument('id'); x.add_argument('--author',required=True); x.add_argument('--timeout',type=int,default=120); x.add_argument('argv',nargs=argparse.REMAINDER)
    return p

def read_json(path):
    return json.load(sys.stdin) if path=='-' else json.loads(Path(path).read_text(encoding='utf-8'))

def run(args):
    st=Store(args.root); cmd=args.cmd
    if cmd=='validate': return st.validate(),0
    if cmd=='backlog': return st.backlog(),0
    if cmd=='show': return st.get(args.id,args.revision),0
    if cmd=='history': return st.history(args.id),0
    if cmd=='context': return st.context(args.id,args.depth,args.limit,revision=args.revision,at=args.at),0
    if cmd=='search': return st.search(args.query,args.kind,args.limit),0
    if cmd=='add': return st.put(read_json(args.file),expected_revision=0),0
    if cmd=='create': return create(st,args),0
    if cmd=='revise': return st.revise(args.id,read_json(args.file),expected_revision=args.expect,author=args.author),0
    a=st.get(args.id)
    if a['kind']!='work': raise KosError('expected a work atom')
    if cmd=='verify':
        # argparse REMAINDER starts after id; options must precede id (documented below).
        argv=args.argv[1:] if args.argv and args.argv[0]=='--' else args.argv
        if not argv or args.timeout<1: raise KosError('provide command argv after -- and positive timeout')
        if a['work']['state']!='active': raise KosError('start work before verification')
        snapshot={'version':SNAPSHOT_VERSION,'before':st.snapshot(),'after':None}
        try:
            r=subprocess.run(argv,capture_output=True,timeout=args.timeout,check=False)
            code=r.returncode; output=r.stdout+b'\n[stderr]\n'+r.stderr
        except subprocess.TimeoutExpired as e:
            code=124; output=(e.stdout or b'')+b'\n[timeout]\n'+(e.stderr or b'')
        except OSError as e:
            code=127; output=str(e).encode()
        try:
            snapshot['after']=st.snapshot()
        except KosError as e:
            snapshot['error']=str(e)
        else:
            if snapshot['before']!=snapshot['after']:
                snapshot['error']='source snapshot changed during verification'
        digest=hashlib.sha256(output).hexdigest()
        # Keep bounded output in git; never run commands that print secrets.
        text=output[:16000].decode('utf-8',errors='replace')
        eid='E-'+uuid.uuid4().hex[:16]
        e=atom(eid,'evidence',f'Verification of {a["id"]}',text or '(empty output)',author=args.author,status='observed',sources=['local subprocess execution'],links=[{'type':'evaluates','target':a['id'],'revision':a['revision']}],context={'verification':{'work_id':a['id'],'argv':argv,'exit_code':code,'output_sha256':digest,'output_bytes':len(output),'truncated':len(output)>16000,'source_snapshot':snapshot}})
        return st.put(e,expected_revision=0),0 if code==0 and 'error' not in snapshot else 1
    w=dict(a['work']); links=list(a['links'])
    if a['revision']!=args.expect: raise KosError('stale work revision')
    if cmd=='start':
        if w['state'] not in ('ready','blocked'): raise KosError('only ready or blocked work can start')
        for l in links:
            if l['type']=='depends_on':
                dep=st.get(l['target'],l.get('revision'))
                if dep['kind']=='work' and dep['work']['state']!='done': raise KosError(f'unfinished dependency: {dep["id"]}')
        w.update(state='active',owner=args.author); w.pop('block_reason',None)
    elif cmd=='block':
        if w['state']!='active': raise KosError('only active work can block')
        w.update(state='blocked',block_reason=args.reason)
    elif cmd=='finish':
        if w['state']!='active': raise KosError('only active work can finish')
        e=st.get(args.evidence)
        w.update(state='done',review=args.review,feedback=args.feedback)
        links.append({'type':'evaluates','target':e['id'],'revision':e['revision']})
    return st.revise(a['id'],{'work':w,'links':links},expected_revision=args.expect,author=args.author),0

def main():
    try:
        args=parser().parse_args()
        obj,code=run(args)
        if args.cmd=='create':
            sys.stdout.buffer.write(canonical(obj).encode('utf-8'))
        else:
            print(canonical(obj),end='')
        return code
    except (KosError,OSError,ValueError,TypeError,KeyError) as e:
        print(f'kos: {e}',file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())

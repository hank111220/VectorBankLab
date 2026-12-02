"""Run the engineer's workflow from a clean archive and an isolated environment."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    steps=[]
    environment=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
    def run(name,command,cwd):
        process=subprocess.run(command,cwd=cwd,env=environment,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (out/(name+'.log')).write_bytes(process.stdout)
        steps.append({'name':name,'exit_code':process.returncode})
        if process.returncode:
            print(process.stdout.decode('utf-8',errors='replace'))
            raise RuntimeError('Failed step: '+name)
    result={'status':'FAIL','platform':platform.platform(),'python':platform.python_version(),
            'commit':os.environ.get('GITHUB_SHA'),'run_id':os.environ.get('GITHUB_RUN_ID'),
            'runner_os':os.environ.get('RUNNER_OS'),'steps':steps,
            'started_utc':datetime.now(timezone.utc).isoformat()}
    try:
        with tempfile.TemporaryDirectory(prefix='vbl-engineer-') as temp:
            folder=Path(temp);archive=folder/'handoff.zip'
            run('01_archive',['git','archive','--format=zip','HEAD','-o',str(archive)],root)
            clean=folder/'交付测试'/'项目源码';clean.mkdir(parents=True)
            with zipfile.ZipFile(archive) as z:z.extractall(clean)
            run('02_create_venv',[sys.executable,'-m','venv','.venv'],clean)
            python=clean/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            run('03_install',[str(python),'-m','pip','install','-r','requirements-scalesim.txt'],clean)
            run('04_doctor',[str(python),'-m','vectorbanklab','doctor'],clean)
            run('05_unit_tests',[str(python),'-m','unittest','discover','-s','tests','-v'],clean)
            run('06_component',[str(python),'research/verify.py'],clean)
            run('07_experiment',[str(python),'-m','vectorbanklab.research','--out','runs/research-001'],clean)
            run('08_replay_fresh',[str(python),'-m','vectorbanklab.research','--out','runs/research-001','--verify'],clean)
            run('09_replay_shipped',[str(python),'-m','vectorbanklab.research','--out','research/结果','--verify'],clean)
            run('10_pruning',[str(python),'research/verify_pruning.py'],clean)
            for filename in ('results.csv','results.json'):
                assert (clean/'runs/research-001'/filename).read_bytes()==(clean/'research/结果'/filename).read_bytes(),filename
            for filename in ('results.csv','results.json','manifest.json'):
                shutil.copy2(clean/'runs/research-001'/filename,out/filename)
            for filename in ('verification.json','pruning.json'):
                shutil.copy2(clean/'research/结果'/filename,out/filename)
            result.update(status='PASS',research_source_sha256=digest(clean/'vectorbanklab/research.py'),
                          results_sha256=digest(out/'results.json'),csv_sha256=digest(out/'results.csv'),
                          clean_archive_sha256=digest(archive),all_outputs_equal_shipped=True)
    finally:
        result['finished_utc']=datetime.now(timezone.utc).isoformat()
        (out/'platform.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()

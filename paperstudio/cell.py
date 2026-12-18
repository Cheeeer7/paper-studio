"""Loaded in a Windows AppContainer only, via an inherited two-way pipe."""
import os,sys,json,base64,io,random,re,platform,importlib.metadata
from pathlib import Path
# The shared distribution runtime has a host path in its ._pth file. Notebook
# imports work without it and must not resolve files beside the host program.
prefix=Path(sys.executable).parent.resolve()
sys.path[:]=[sys.argv[1],*(p for p in sys.path if Path(p).resolve().is_relative_to(prefix))]
# No login / storage / editor environment is inherited. Use the data that
# matches the bundled projection libraries, not a host-wide PostGIS install.
for name,folder in (('PROJ_DATA','rasterio/proj_data'),('PROJ_LIB','rasterio/proj_data'),('GDAL_DATA','rasterio/gdal_data')):
    if (Path(sys.argv[1])/folder).is_dir():os.environ[name]=str(Path(sys.argv[1])/folder)

from ipykernel.inprocess.manager import InProcessKernelManager
from ipykernel.inprocess.ipkernel import InProcessKernel
from ipykernel.iostream import IOPubThread
from traitlets import default

class PipeKernel(InProcessKernel):
    @default('iopub_thread')
    def _local_pub(self):
        # IOPubThread.schedule sends synchronously when its background thread
        # has not been started. This avoids relying on socket wakeups inside
        # a capability-free Windows AppContainer and keeps Jupyter messages.
        return IOPubThread(self._underlying_iopub_socket)

manager=InProcessKernelManager()
manager.kernel=kernel=PipeKernel(parent=manager,session=manager.session)
session=manager.client();session.start_channels();shell=kernel.shell
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','DejaVu Sans'],'axes.unicode_minus':False})
random.seed(42);np.random.seed(42)
shell.user_ns.update(np=np,plt=plt,random=random)
versions={x:importlib.metadata.version(x) for x in ('ipykernel','numpy','matplotlib')};versions['python']=platform.python_version()
for raw in sys.stdin:
    code=json.loads(raw)['code'];outputs=[];plots=[];budget=0
    try:
        msg=session.execute(code,allow_stdin=False,store_history=True)
        count=session.get_shell_msg(timeout=5)['content'].get('execution_count',0)
        while session.iopub_channel.msg_ready():
            event=session.get_iopub_msg(timeout=2);m=event['content'];kind=event['msg_type']
            if kind=='stream':txt=m.get('text','')
            elif kind=='error':txt='\n'.join(m.get('traceback',[]))
            elif kind in ('execute_result','display_data'):txt=m.get('data',{}).get('text/plain','')
            else:continue
            if budget>=32000 or len(outputs)>=120:continue
            txt=re.sub(r'\x1b\[[0-9;]*m','',txt)[:32000-budget];budget+=len(txt)
            outputs.append({'type':'error' if kind=='error' else 'text','text':txt})
        for n in plt.get_fignums()[:4]:
            fig=plt.figure(n);buf=io.BytesIO();fig.savefig(buf,dpi=145,bbox_inches='tight',format='png')
            if buf.tell()>2600000 or sum(len(x) for x in plots)+4*((buf.tell()+2)//3)>5100000:raise ValueError('图像过大，请减小画布。')
            plots.append(base64.b64encode(buf.getvalue()).decode())
        for x in plots:outputs.append({'type':'image','data':x})
    except Exception as exc:
        count=None;outputs.append({'type':'error','text':str(exc)[:600]})
    finally:plt.close('all')
    names={k[:120]:type(v).__name__[:100] for k,v in list(shell.user_ns.items())[-70:] if isinstance(k,str) and not k.startswith('_') and k not in ('In','Out','get_ipython','exit','quit','open','np','plt','random')}
    print(json.dumps(dict(outputs=outputs,count=count,variables=names,versions=versions,seed=42),ensure_ascii=False),file=sys.__stdout__,flush=True)

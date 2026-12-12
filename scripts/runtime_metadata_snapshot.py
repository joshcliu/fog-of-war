"""Bounded read-only metadata inventory; never imports or executes bot libraries."""

REMOTE_READER = r'''
from datetime import datetime,timezone
from email.parser import Parser
import hashlib,json,pathlib,shutil,sys
root=pathlib.Path(sys.argv[1]).resolve()
path=(root/sys.argv[2]).resolve()
assert path.is_relative_to(root/'results') and path.name=='installation-manifest.json'
assert path.stat().st_size<=1024*1024
data=path.read_bytes();assert hashlib.sha256(data).hexdigest()==sys.argv[3]
manifest=json.loads(data)
python=pathlib.Path(manifest['python']);venv=python.parent.parent
assert venv.is_relative_to(root/'.build')
sites=list((venv/'lib').glob('python*/site-packages'));assert len(sites)==1
site=sites[0]
files={};total=0
def read(p):
 global total
 assert p.resolve().is_relative_to(root) and not p.is_symlink()
 s=p.stat();assert s.st_size<=512*1024
 text=p.read_bytes();after=p.stat()
 assert (s.st_size,s.st_mtime_ns)==(after.st_size,after.st_mtime_ns)
 total+=len(text);assert total<=4*1024*1024
 files[str(p.relative_to(root))]=hashlib.sha256(text).hexdigest()
 return text.decode('utf-8')
distributions={}
for info in sorted(site.glob('*.dist-info')):
 if info.name.split('-')[0].lower().replace('_','-') not in ('numpy','chess','python-chess','fow-rust'):
  continue
 meta=Parser().parsestr(read(info/'METADATA'))
 name=meta['Name'].lower().replace('_','-');assert name not in distributions
 wheel=read(info/'WHEEL') if (info/'WHEEL').is_file() else None
 metadata_files=[]
 for p in sorted(info.rglob('*')):
  if not p.is_file():continue
  rel=p.relative_to(info)
  # Installation receipts/direct_url/RECORD can contain build-host paths.
  # Inventory only public runtime metadata and bundled license notices.
  include=(str(rel) in ('METADATA','WHEEL','top_level.txt') or
           rel.parts[0].lower()=='licenses' or
           p.name.lower().startswith(('license','copying','notice','authors')))
  if not include:continue
  key=str(p.relative_to(root))
  if key not in files:read(p)
  metadata_files.append(dict(path=key,bytes=p.stat().st_size,sha256=files[key]))
 distributions[name]=dict(name=meta['Name'],version=meta['Version'],requires=meta.get_all('Requires-Dist',[]),wheel=wheel,
  metadata=str((info/'METADATA').relative_to(root)),metadataFiles=metadata_files)
inventory={}
for name in ('numpy','numpy.libs','chess','fow_rust'):
 folder=site/name
 if not folder.is_dir():continue
 entries=[]
 for p in sorted(folder.rglob('*')):
  if p.is_file() and '__pycache__' not in p.parts:
   assert p.resolve().is_relative_to(root)
   entries.append(dict(path=str(p.relative_to(site)),bytes=p.stat().st_size,symlink=p.is_symlink()))
 assert len(entries)<=10000
 inventory[name]=dict(files=len(entries),bytes=sum(e['bytes'] for e in entries),entries=entries)
native_init=site/'fow_rust/__init__.py'
initializer=read(native_init) if native_init.is_file() else None
cfg=read(venv/'pyvenv.cfg')
sf=pathlib.Path(manifest['stockfish'])
assert sf.resolve().is_relative_to(root/'.build')
release=[]
release_hashes={}
for p in sorted(sf.parent.rglob('*')):
 if p.is_file():
  assert p.resolve().is_relative_to(root/'.build')
  release.append(dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,symlink=p.is_symlink()))
  if p!=sf:
   read(p)
   release_hashes[str(p.relative_to(root))]=files[str(p.relative_to(root))]
assert len(release)<=2000
tool_path=':'.join(map(str,(root/'.tools/bin',pathlib.Path.home()/'.local/bin',
                          pathlib.Path('/usr/local/bin'),pathlib.Path('/usr/bin'),pathlib.Path('/bin'))))
capabilities=dict(tools={name:shutil.which(name,path=tool_path)
                        for name in ('runsc','docker','podman','unshare','readelf','ldd')},
                  kernelSettings={},toolsExecuted=False)
for setting in ('/proc/sys/kernel/unprivileged_userns_clone','/proc/sys/user/max_user_namespaces'):
 p=pathlib.Path(setting)
 try:
  value=p.read_text();assert len(value)<128
  capabilities['kernelSettings'][setting]=value.strip()
 except (OSError,AssertionError):capabilities['kernelSettings'][setting]=None
print(json.dumps(dict(capturedAt=datetime.now(timezone.utc).isoformat(),manifest=str(path.relative_to(root)),
 manifestSha256=sys.argv[3],python=str(python.relative_to(root)),sitePackages=str(site.relative_to(root)),
 interpreterTarget=str(python.resolve()),venvConfiguration=cfg,distributions=distributions,
 packageFiles=inventory,stockfishReleaseFiles=release,stockfishSourceSha256=release_hashes,
 nativeInitializer=initializer,metadataSha256=files,bytesRead=total,deploymentCapabilities=capabilities,
 readOnly=True,librariesImported=False,nativeExecuted=False,
 limitations=['Distribution metadata and file sizes, not an import/ABI/CPU compatibility test.',
              'Package payloads were not hashed; frozen binary identity remains in the installation manifest.',
              'No source upload, package creation, environment mutation or benchmark execution.'])))
'''

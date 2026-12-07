"""Check that the second Explorer launch can forward the file through a private test pipe."""
from pathlib import Path
import sys,uuid,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import QCoreApplication,QTimer
from fastcapture.app.instance import InstanceBroker
app=QCoreApplication([])
broker=InstanceBroker()
test_path=str(Path("icon/logo.png").resolve())
if len(sys.argv)>1:
    broker.name=sys.argv[1]
    assert not broker.start([test_path])
else:
    broker.name+="QA-"+uuid.uuid4().hex
    assert broker.start([])
    received=[]
    broker.requested.connect(lambda paths:(received.extend(paths),app.quit()))
    child=subprocess.Popen([sys.executable,__file__,broker.name])
    QTimer.singleShot(10000,app.quit)
    app.exec()
    assert child.wait(timeout=10)==0 and received==[test_path],received
    print("Second process forwarded the requested image to the existing process.")
broker.close()

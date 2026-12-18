"""Export ground-state selections only. No hull or other property is scored."""
import sys,json
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'benchmark_runner'))
from magbench.scoring import evaluate
if __name__=='__main__':
    predictions=Path(sys.argv[1])
    report=evaluate(root/'targets',json.loads(predictions.read_text()),predictions.parent,ground_only=True)
    out={'protocol_version':report['protocol_version'],'ground_state':report['dimensions']['ground_state'],'ground_state_breakdown':report['ground_state_breakdown'],'materials':[{k:r[k] for k in ('id','name','ground_state_pass','details')} for r in report['materials']]}
    Path(sys.argv[2]).write_text(json.dumps(out,indent=2,allow_nan=False))

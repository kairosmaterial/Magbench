"""Offline tests only. No checkpoints or GPU required."""
import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
D=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(D/'benchmark_runner'))
from magbench import cli, scoring, adapters
from magbench.self_hull import read,write
T=D/'targets';P=D/'tests/pilot';H=D/'hull_inputs'
class Integration(unittest.TestCase):
 def test_candidate_and_phonon_provenance(self):
  key='007'
  target=read(T/'ground_state.json')[key]
  moments=target['reference_magmoms_muB']
  good=dict(seed_index=1,energy_eV=0.,magmoms_muB=moments)
  failed=dict(good,converged=False,seed_index=0,energy_eV=-100.)
  self.assertFalse(scoring.ground_match(failed,target,len(moments)))
  self.assertIsNone(scoring.ground_alignment(failed,target,len(moments)))
  row=dict(converged_candidates=[failed,good],property_seed_index=1)
  selected,info=scoring.select_ground_candidate(row,target,len(moments))
  self.assertEqual(selected,good)
  self.assertEqual(info['lowest_energy_eV'],0.)
  with tempfile.TemporaryDirectory() as root:
   def score():
    report=scoring.evaluate(T,{key:row},root,partial=True)
    return next(m for m in report['materials'] if m['id']==key)
   with patch.object(scoring,'phonon_error',return_value=dict(stable=True,W1_THz=0.)) as phonon:
    self.assertEqual(score()['scores']['phonons'],1.)
    for seed in (99,True,None):
     if seed is None:row.pop('property_seed_index')
     else:row['property_seed_index']=seed
     result=score()
     self.assertEqual(result['scores']['ground_state'],1.)
     self.assertEqual(result['scores']['phonons'],0.)
     self.assertIn('property_seed_index',result['details']['phonons']['failed'])
    row['converged_candidates']=[failed]
    self.assertTrue(all(v==0 for v in score()['scores'].values()))
    self.assertEqual(phonon.call_count,1)
 def test_pilot_and_cache(self):
  expected=read(P/'hull_energies.json')
  pred=read(P/'predictions.json')
  with tempfile.TemporaryDirectory() as root:
   run=Path(root)
   with self.assertRaises(ValueError):
    scoring.evaluate(T,pred,run)
   targets=read(T/'ground_state.json')
   for k,row in pred.items():
    cli.save(run/f'completed/{k}/ground_state.json',row)
   cli.save(run/'errors.json',{k+'/ground_state':{} for k in targets if k not in pred})
   cli.save(run/'predictions.json',pred)
   cli.save(run/'checkpoint',{})
   def call(*args):
    with patch.object(sys,'argv',['magbench',*map(str,args)]):cli.main()
   call('select','--inputs',D/'inputs','--targets',T,'--run',run,'--output',run/'selection.json')
   assert set(read(run/'selection.json')['selected_seed_indices'])=={'107'}
   seen=[]
   with open(H/'competitors.jsonl','rt') as f:
    samples=[x for x in map(json.loads,f) if x['entry_id'] in expected]
   class Replay:
    def __init__(self,*args,**kw):pass
    def energy(self,atoms,m):
     x=samples[len(seen)]
     assert atoms.get_chemical_symbols()==x['species']
     assert np.allclose(atoms.get_scaled_positions(wrap=False),x['fractional_positions'])
     assert np.allclose(atoms.cell.array,x['cell_A']) and np.array_equal(m,x['magmoms_muB'])
     seen.append(x['entry_id'])
     return expected[x['entry_id']]
   with patch.object(adapters,'ProphetSpinV1',Replay):
    for _ in range(2):
     call('run','--inputs',D/'inputs','--checkpoint',run/'checkpoint','--output',run,'--materials','107','110','--stages','hull','--ground-state-barrier',run/'selection.json')
   self.assertEqual(len(seen),23)
   self.assertEqual(read(run/'hull_energies.json'),expected)
   call('score','--targets',T,'--predictions',run/'predictions.json','--hull-system','As-Mn','--output',run/'scored.json')
   result=read(run/'scored.json')
   self.assertNotIn('total_score',result)
   self.assertAlmostEqual(result['materials'][0]['hull_score'],.9244671382404498)
   self.assertEqual(result['materials'][1]['hull_score'],0)
   pred['107']['energy_eV']=1e5
   again=scoring.evaluate(T,pred,run,hull_system='As-Mn')
   self.assertEqual(again,result)
   with self.assertRaises(ValueError):scoring.evaluate(T,pred,run)
   expected.pop(seen[0]);write(run/'hull_energies.json',expected)
   with self.assertRaises(ValueError):scoring.evaluate(T,pred,run,hull_system='As-Mn')
 def test_dft_and_isolation(self):
  pool=read(T/'hull_pool.json')['competitors']
  mp=read(D/'01_refined_structures_240/mp_hull/mp_reference_entries.json')
  energies={r['entry_id']:r['uncorrected_energy_eV'] for r in mp if r['entry_id'] in pool}
  self.assertEqual(len(energies),9424)
  gs=read(T/'ground_state.json');h=read(T/'hull.json')
  pred={k:{'converged_candidates':[dict(energy_eV=h[k]['reference_energy_eV'],seed_index=0,magmoms_muB=t['reference_magmoms_muB'])]} for k,t in gs.items() if k in h}
  with tempfile.TemporaryDirectory() as root:
   path=Path(root)/'hull_energies.json'
   write(path,energies)
   r=scoring.evaluate(T,pred,root)
   self.assertEqual([r['dimensions'][k]['materials'] for k in ['ground_state','hull','phonons','J','magnetovolume']],[240,190,111,168,131])
   cfg=read(T/'scoring.json')
   manifest=read(D/'inputs'/'manifest.json')
   self.assertEqual(manifest['version'],r['protocol_version'])
   self.assertEqual(manifest['cohorts'],cfg['cohorts'])
   self.assertEqual(set(cfg['cohorts']['hull']),set(h)-{'080'})
   self.assertTrue(set(cfg['cohorts']['magnetovolume']) <= set(cfg['cohorts']['J']))
   rows={row['id']:row for row in r['materials']}
   for key in ('033','080','108','208'):
    self.assertTrue(rows[key]['ground_state_pass'])
    scores=rows[key]['scores']
    self.assertIsNone(scores['J'])
    self.assertIsNone(scores['magnetovolume'])
    self.assertEqual(scores['hull'] is None,key=='080')
    self.assertEqual(scores['phonons'] is not None,key=='108')
   with self.assertRaisesRegex(ValueError,'No scored targets'):
    scoring.evaluate(T,pred,root,hull_system='Co-F-K')
   self.assertEqual(r['ground_state_breakdown']['original']['hits'],191)
   self.assertAlmostEqual(r['dimensions']['hull']['mean_material_score'],1)
   assert max(x['details']['hull']['absolute_error_meV_atom'] for x in r['materials'] if x['id'] in cfg['cohorts']['hull'])<1e-7
   for k in set(gs)-set(h):
    n=len(gs[k]['reference_magmoms_muB'])
    pred[k]={'converged_candidates':[dict(energy_eV=0.,seed_index=0,magmoms_muB=[1,-1]+[0.]*(n-2)),dict(energy_eV=n*.001,seed_index=1,magmoms_muB=[.05]*n)]}
   s=scoring.evaluate(T,pred,root)
   self.assertEqual(s['ground_state_breakdown']['nonmagnetic']['hits'],49)
   for k in ('hull','phonons','J','magnetovolume'):self.assertEqual(r['dimensions'][k],s['dimensions'][k])
   self.assertAlmostEqual(s['total_score']-r['total_score'],49*.2/240)
   corrected={k:v+pool[k]['correction_eV'] for k,v in energies.items()}
   for k,x in h.items():pred[k]['converged_candidates'][0]['energy_eV']+=x['mp2020_correction_eV']
   write(path,corrected)
   self.assertAlmostEqual(scoring.evaluate(T,pred,root,already_corrected=True)['dimensions']['hull']['mean_material_score'],1)
if __name__=='__main__':unittest.main(verbosity=2)

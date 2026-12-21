import pytest
import yaml
from leaderboard.tasks import entries
from leaderboard.datasets import load_datasets, references
from leaderboard.site import ROOT, build


def write_record(root, record):
    path=root/'datasets'/f"{record['dataset_key']}.yml"
    path.write_text(yaml.safe_dump(record,sort_keys=False))
    return path


def test_seed_datasets_and_references():
    records=load_datasets(ROOT)
    models, _ = entries(ROOT)
    usage = references(models, records)
    assert set(usage) == {'elementa-spin', 'prophet-pretrain'}
    assert {r[0] for r in usage['elementa-spin']} == {'prophet-spin', 'mmace-fine-tuned'}
    assert [r[0] for r in usage['prophet-pretrain']] == ['prophet-spin']
    with pytest.raises(ValueError, match='Missing training dataset'):
        references(models, {})


@pytest.mark.parametrize('section',[None,'magnetic','method','benchmark_overlap','authors'])
def test_dataset_unknown_keys_rejected(checkout,section):
    records=load_datasets(checkout);record=records['elementa-spin']
    target=record if section is None else record.setdefault(section,[{'name':'Researcher','affiliation':'Institute'}])[0] if section=='authors' else record.setdefault(section,{})
    target['unexpected_field']=True;write_record(checkout,record)
    with pytest.raises(Exception,match='unexpected_field'):load_datasets(checkout)


@pytest.mark.parametrize('field,value',[('n_structures',-1),('n_elements',2.5),('open','yes'),('date_added','20 November'),('url','javascript:alert(1)')])
def test_dataset_invalid_values_rejected(checkout,field,value):
    record=load_datasets(checkout)['elementa-spin'];record[field]=value;write_record(checkout,record)
    with pytest.raises(Exception):load_datasets(checkout)


def test_record_identity_parents_and_element_count(checkout):
    record=load_datasets(checkout)['elementa-spin'];record['parent_datasets']=['missing'];write_record(checkout,record)
    with pytest.raises(ValueError,match='Missing parent'):load_datasets(checkout)
    record['parent_datasets']=['elementa-spin'];write_record(checkout,record)
    with pytest.raises(ValueError,match='cycle'):load_datasets(checkout)
    record['parent_datasets']=[];record['n_elements']=1;write_record(checkout,record)
    with pytest.raises(ValueError,match='element count'):load_datasets(checkout)


def test_dataset_symlink_rejected(checkout,tmp_path):
    path=checkout/'datasets/elementa-spin.yml';external=tmp_path/'record.yml';path.rename(external);path.symlink_to(external)
    with pytest.raises(ValueError,match='ordinary'):load_datasets(checkout)


def test_optional_dataset_fields_are_absent_and_not_printed(checkout,tmp_path):
    record={'name':'Example dataset','dataset_key':'example','description':'Atomic structures.','open':False,'magnetic':{'site_moments':True,'spin_mode':'collinear'}}
    write_record(checkout,record);assert load_datasets(checkout)['example']==record
    build(root=checkout,output=tmp_path/'output');page=(tmp_path/'output/datasets.html').read_text()
    assert 'id="example"' not in page
    assert 'to be provided' not in page
    record['open']=True;write_record(checkout,record)
    with pytest.raises(Exception):load_datasets(checkout)
    record.update(url='https://example.org/data',license='MIT');write_record(checkout,record);load_datasets(checkout)
    record['description']='to be provided';write_record(checkout,record)
    with pytest.raises(Exception):load_datasets(checkout)


def test_new_dataset_requires_magnetic_information(checkout):
    record={'name':'Example dataset','dataset_key':'example','description':'Atomic structures.','open':False}
    write_record(checkout,record)
    with pytest.raises(Exception,match='magnetic'):load_datasets(checkout)


def test_current_training_links(tmp_path):
    build(output=tmp_path)
    page = (tmp_path/'datasets.html').read_text()
    for key in ('prophet-spin', 'mmace-fine-tuned'):
        assert f'href="models/{key}.html"' in page
        assert 'datasets.html#elementa-spin' in (tmp_path/f'models/{key}.html').read_text()
    elements = load_datasets(ROOT)['elementa-spin']['elements']
    assert len(elements) == 85
    assert page.count('<p>Elements · ' + ', '.join(elements) + '</p>') == 1
    assert '8,674,525' in page and '85 elements' in page
    assert 'ELEMENTA-Spin v' not in page
    for url in ('https://huggingface.co/datasets/kairosmaterial/ELEMENTA','https://huggingface.co/datasets/facebook/OMAT24','https://figshare.com/articles/dataset/Materials_Project_Trjectory_MPtrj_Dataset/23713842'):
        assert f'href="{url}"' in page


def test_description_links_escape_markup_and_reject_script_urls(checkout,tmp_path):
    record=load_datasets(checkout)['elementa-spin']
    record['description']='[Public source](https://example.org/data) <script>bad()</script> [Unsafe](javascript:alert)'
    write_record(checkout,record);build(root=checkout,output=tmp_path/'output')
    text=(tmp_path/'output/datasets.html').read_text()
    assert '<a href="https://example.org/data">Public source</a>' in text
    assert '<script>bad()' not in text and 'href="javascript:' not in text


def test_unknown_merged_release_is_not_treated_as_closed_or_open(checkout,tmp_path):
    record=load_datasets(checkout)['prophet-pretrain']
    assert 'open' not in record and 'url' not in record and 'license' not in record
    build(root=checkout,output=tmp_path/'output')
    block=(tmp_path/'output/datasets.html').read_text().split('id="prophet-pretrain"')[1].split('</section>')[0]
    assert '<dt>Open</dt>' not in block
    record['dataset_key']='new-corpus';write_record(checkout,record)
    with pytest.raises(Exception,match='open'):load_datasets(checkout)

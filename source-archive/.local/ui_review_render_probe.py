import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import streamlit as st
from streamlit_trapfinder import load_engine,show_results
engine=load_engine()
results=json.loads(Path(__file__).with_name('ui_review_render_data.json').read_text('utf-8'))
for item in results.values():
    for case in item['search']['cases']:case['contract']=SimpleNamespace(**case['contract'])
show_results(st,engine,results)

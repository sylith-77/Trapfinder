"""Read-only review screen for saved actual API responses. Never generates, searches or embeds."""
import json
from pathlib import Path

import streamlit as st
from generation_demo import load_demo
from streamlit_trapfinder import load_engine, show_results

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title='Trapfinder · 실제 생성 결과 리뷰', layout='wide')
st.title('실제 생성 결과 리뷰')
st.caption('공개 CUAD 저장 근거와 실제 API 응답입니다. 이 화면은 OCR·검색·모델 API를 호출하지 않습니다.')
engine = load_engine()
engine.read_env(ROOT)
results = load_demo(engine)
for question, item in results.items():
    path = ROOT/'evaluation/mvp_finish_20261117'/f'actual_{question}.json'
    if path.is_file():
        item['explanation'] = json.loads(path.read_text('utf-8'))['result']
show_results(st, engine, results)

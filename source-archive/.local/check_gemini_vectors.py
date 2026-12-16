import json,os,sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
from dotenv import load_dotenv
load_dotenv(root/'.env',override=False)
from gemini_backend import GeminiAPIEncoder, GeminiAPIError
encoder=GeminiAPIEncoder(state=root/'.local/trapfinder-gemini')
texts=['This Agreement is governed by the laws of Delaware.',
       'The Agreement automatically renews unless written notice is provided 30 days before expiration.']
report={'model':'gemini-embedding-001','dimension':768}
try:
    first,lengths=encoder.encode(texts)
    reverse,_=encoder.raw_embed(list(reversed(texts)),'RETRIEVAL_DOCUMENT')
    cosine=[sum(a*b for a,b in zip(first[i],reverse[1-i])) for i in range(2)]
    assert all(value>.99999 for value in cosine)
    query,_=encoder.encode_query(['agreement governed by the laws of the state or country'])
    report.update(status='passed',input_order_reverse_cosines=cosine,document_input_tokens=lengths,
                  vector_count=2,query_vector_count=len(query),l2_norms=[sum(v*v for v in row)**.5 for row in first],
                  stats=encoder.stats)
except GeminiAPIError as exc:
    report.update(status='api_blocked',error=exc.info)
(root/'evaluation/gemini_run/vector_probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))

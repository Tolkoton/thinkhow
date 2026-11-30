import time, json, subprocess, sys, requests
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
P = "pocket-lawyer-431614"
tok = subprocess.check_output(["gcloud","auth","print-access-token"], text=True).strip()
exp = OTLPSpanExporter(endpoint="https://telemetry.googleapis.com/v1/traces",
    headers={"Authorization": f"Bearer {tok}", "x-goog-user-project": P})
prov = TracerProvider(resource=Resource.create({"service.name": "thinkhow-spike", "gcp.project_id": P}))
prov.add_span_processor(SimpleSpanProcessor(exp))
tr = prov.get_tracer("spike316")
with tr.start_as_current_span("reply") as root:
    with tr.start_as_current_span("router") as s:
        s.set_attribute("llm.kind", "RouterAnswer"); s.set_attribute("thinkhow.turn", 1); s.set_attribute("thinkhow.decision.candidates", ["fde-case", "issue-tree"]); s.set_attribute("thinkhow.search", False); time.sleep(0.05)
tid = format(root.get_span_context().trace_id, "032x"); print("trace", tid)
prov.shutdown()
for i in range(12):
    time.sleep(5)
    r = requests.get(f"https://cloudtrace.googleapis.com/v1/projects/{P}/traces/{tid}", headers={"Authorization": f"Bearer {tok}"})
    if r.status_code == 200: print(json.dumps(r.json())[:700]); break
    print(r.status_code, r.text[:120])

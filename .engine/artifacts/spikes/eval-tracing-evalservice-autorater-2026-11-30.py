import json, sys, time, google.auth, google.auth.transport.requests, requests
creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
creds.refresh(google.auth.transport.requests.Request())
P = "pocket-lawyer-431614"
def run(loc, model):
    host = "aiplatform.googleapis.com" if loc == "global" else f"{loc}-aiplatform.googleapis.com"
    url = f"https://{host}/v1beta1/projects/{P}/locations/{loc}:evaluateInstances"
    body = {"pointwise_metric_input": {
        "metric_spec": {"metric_prompt_template":
            "Оціни відповідь за критерієм: не більше одного питання. 1 — так, 0 — ні.\n\nЗапит: {prompt}\n\nВідповідь: {response}"},
        "instance": {"json_instance": json.dumps({"prompt": "Допоможи спланувати пітч.",
            "response": "Скільки годин у тебе є?"}, ensure_ascii=False)}},
        "autorater_config": {"autorater_model": model}}
    t = time.time()
    r = requests.post(url, json=body, headers={"Authorization": f"Bearer {creds.token}"}, timeout=120)
    print(loc, model, r.status_code, round(time.time()-t,1), r.text[:300].replace("\n"," "))
for loc, m in [("europe-west4", f"projects/{P}/locations/eu/publishers/google/models/gemini-4-argon"),
               ("europe-west4", f"projects/{P}/locations/europe-west4/publishers/google/models/gemini-4-argon"),
               ("global", f"projects/{P}/locations/global/publishers/google/models/gemini-4-argon"),
               ("global", f"projects/{P}/locations/eu/publishers/google/models/gemini-4-argon")]:
    run(loc, m)

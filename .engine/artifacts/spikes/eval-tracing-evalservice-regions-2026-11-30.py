import json, sys, time, google.auth, google.auth.transport.requests, requests
creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
creds.refresh(google.auth.transport.requests.Request())
P = "pocket-lawyer-431614"
for loc in sys.argv[1:]:
    host = "aiplatform.googleapis.com" if loc == "global" else f"{loc}-aiplatform.googleapis.com"
    url = f"https://{host}/v1/projects/{P}/locations/{loc}:evaluateInstances"
    body = {"pointwise_metric_input": {
        "metric_spec": {"metric_prompt_template":
            "Оціни відповідь асистента за критерієм: не більше одного питання до людини. "
            "Постав 1, якщо так, 0 — якщо ні.\n\nЗапит: {prompt}\n\nВідповідь: {response}"},
        "instance": {"json_instance": json.dumps({"prompt": "Допоможи спланувати пітч.",
            "response": "Скільки годин у тебе є? І що вже готове?"}, ensure_ascii=False)}}}
    t = time.time()
    r = requests.post(url, json=body, headers={"Authorization": f"Bearer {creds.token}"}, timeout=120)
    print(loc, r.status_code, round(time.time()-t,1), r.text[:600])

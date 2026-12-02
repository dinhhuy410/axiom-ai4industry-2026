def run_inference(questions, *, retrieve, answer, top_k):
    predictions = []
    for question in questions:
        if question["attachments"]:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "UNSUPPORTED_ATTACHMENT",
                "diagnostics": {},
            })
            continue

        options = question.get("options")
        if not isinstance(options, dict) or options.keys() != {"A", "B", "C", "D"}:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "INVALID_QUESTION",
                "diagnostics": {},
            })
            continue

        evidence = retrieve(question, top_k)
        if evidence == []:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "NO_EVIDENCE",
                "diagnostics": {},
            })
            continue

        try:
            result = answer(question, evidence)
        except RuntimeError:
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "INFERENCE_ERROR",
                "diagnostics": {},
            })
            continue

        choice, diagnostics = result
        if choice not in ("A", "B", "C", "D"):
            predictions.append({
                "id": question["id"],
                "choice": None,
                "status": "ERROR",
                "error_code": "INVALID_CHOICE",
                "diagnostics": diagnostics,
            })
            continue

        predictions.append({
            "id": question["id"],
            "choice": choice,
            "status": "OK",
            "diagnostics": diagnostics,
        })
    return predictions

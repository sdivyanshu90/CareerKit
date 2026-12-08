"""Migration guidance for collecting candidate-supplied employer confirmations."""

if __name__ == "__main__":
    raise SystemExit(
        "Legacy results.json flags can include pages that merely lost their form. "
        "Inspect the employer's receipt and record it with "
        "career applications receipt add JOB_ID --kind application_id --value ID."
    )

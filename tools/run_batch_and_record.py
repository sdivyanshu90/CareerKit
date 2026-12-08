"""Migration guidance for the retired automated batch submission experiment."""

if __name__ == "__main__":
    raise SystemExit(
        "Use uv run python tools/apply_batch.py --count N to select roles "
        "and $career-apply to prepare a reviewed package. After submitting, "
        "record the employer's confirmation with career applications receipt add."
    )

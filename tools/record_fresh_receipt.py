"""Migration guidance for the retired free-text batch receipt writer."""

if __name__ == "__main__":
    raise SystemExit(
        "Record the employer's confirmation with uv run career applications receipt add JOB_ID "
        "--kind confirmation_url --value URL --channel ats. "
        "For an employer email, application ID or screenshot, see "
        "uv run career applications receipt add --help."
    )

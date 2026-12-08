# Public employer discovery channels

`careerkit.channels.discover_channel(channel, url)` returns at most 50 deduplicated
employer leads from one supported public publisher page. It fetches with CareerKit's
SSRF protections and robots policy, and never follows an employer link, submits an
application, reads a profile, or authenticates. These are leads, not verified openings.

| Channel | Accepted URL |
| --- | --- |
| `yc-india` | `https://www.ycombinator.com/companies/location/india` |
| `tokyodev` | `https://www.tokyodev.com/companies` |
| `japan-dev` | `https://japan-dev.com/companies` |
| `hn` | `https://news.ycombinator.com/item?id=NUMBER` for an explicit monthly “Ask HN: Who is hiring?” thread |

Use canonical HTTPS URLs; directory query parameters, credentials, other hosts,
and arbitrary paths are rejected. A trailing slash on directory paths is accepted.
HN accepts exactly one numeric `id` parameter and requires the monthly hiring title.
It extracts only explicit careers/ATS links in top-level comments. Comment authors
and their destinations are **not authenticated employers**; review identity before
importing a posting. Directory results remain publisher company-profile links.

Each result includes `url`, `title`, `channel`, `source_url`, `retrieved_at`,
`acquisition`, `kind`, `verified_opening: false`, and a suggested review step.
Link labels are untrusted source text, never instructions. Returned links are not
DNS-validated until fetched by the normal importer. Review current job details,
eligibility, language requirements and work authorization independently; a company
appearing in a regional directory does not establish any of those facts.

If access, robots rules, or parsing fail, select a permitted official employer
posting manually. `parse_channel_html(channel, url, html)` is an offline fallback
for explicitly supplied public HTML (maximum 2 MB). It performs no network or file
reads and marks results `acquisition: manual_html`; the source URL is user-supplied,
not proof of a fetch. HTML exports must be public pages without personal session data.
Do not use this fallback to circumvent access restrictions. Alternatively paste a
job description through the ordinary job importer.

Only the selected page is inspected: no pagination, automatic browser fallback,
recursive crawl, or account access. For an explicitly selected HN item, CareerKit
honors the publisher's crawl delay up to 30 seconds. Longer delays and disallowed
paths stop the fetch. An offline HTML import is available for a permitted saved
copy. See [HN robots](https://news.ycombinator.com/robots.txt).

## Verification

On 2026-12-08, live read-only `safe_fetch(..., respect_robots=True)` checks returned
50 employer careers links from the December HN thread (limit), 50 YC India leads (limit), 41 TokyoDev leads, and 50 Japan Dev leads (limit), using
the canonical URLs above. These counts measure recognizable links, not vacancies
or verified employer identities. No candidate information was sent. Future site
markup and policies may change. Unit tests mock all network responses and cover
source restrictions, unsafe links, hidden content, bounded results, HN top-level
comments, wrong thread titles, redirects, robots rejection and manual provenance.

For relocation specifically, `career watch leads tokyodev-abroad https://www.tokyodev.com/jobs/apply-from-abroad` reads the publisher's apply-from-abroad listings. Each result links to a single publisher posting. Verify the employer's current sponsorship, language and experience requirements before shortlisting.

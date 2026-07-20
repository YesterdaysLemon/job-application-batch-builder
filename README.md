# Job Application Batch Builder

An evidence-first Codex plugin and reusable skill for researching current job
postings and producing truthful, role-specific application batches.

[Project website](https://job-application-batch-builder.alirezaafshan4.chatgpt.site)
· [Privacy](https://job-application-batch-builder.alirezaafshan4.chatgpt.site/privacy)
· [Terms](https://job-application-batch-builder.alirezaafshan4.chatgpt.site/terms)
· [Support](https://job-application-batch-builder.alirezaafshan4.chatgpt.site/support)

## What it does

- Builds an evidence map from candidate-authorized resumes, transcripts,
  repositories, GitHub profiles, and stated constraints.
- Finds and ranks current roles against verified qualifications.
- Creates ATS-readable, role-specific resumes and cover letters.
- Consolidates related projects without inventing employers, dates, metrics, or
  skills.
- Audits claims, privacy, file structure, and rendered DOCX/PDF output before
  packaging.
- Leaves application submission and employer contact to a separately authorized
  action.

## Repository layout

```text
.codex-plugin/plugin.json
assets/
skills/build-job-application-batches/
├── SKILL.md
├── agents/openai.yaml
├── references/
└── scripts/
```

The Python scripts use only the standard library.

## Use the skill

Clone the repository, then copy `skills/build-job-application-batches` into your
Codex skills directory.

PowerShell:

```powershell
Copy-Item -Recurse `
  .\skills\build-job-application-batches `
  "$env:USERPROFILE\.codex\skills\"
```

macOS or Linux:

```bash
cp -R skills/build-job-application-batches \
  "${CODEX_HOME:-$HOME/.codex}/skills/"
```

Restart or reload Codex after installation. You can then ask Codex to research
jobs and build a tailored application batch from evidence you authorize it to
use.

## Privacy

This repository contains the reusable workflow, brand assets, and local audit
utilities only. It does not include candidate resumes, transcripts, application
packages, phone numbers, email addresses, credentials, or generated job-search
materials. No hosted backend or telemetry is included.

Review the [privacy policy](https://job-application-batch-builder.alirezaafshan4.chatgpt.site/privacy)
before use.

## License

No software license has been selected for this repository yet.

## Project status

This is an early public release. It is a community project and is not an OpenAI
product.

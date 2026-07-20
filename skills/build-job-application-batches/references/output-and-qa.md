# Output and QA specification

Use this reference when creating a multi-role application batch.

## Batch structure

Use stable, sanitized names:

```text
application-batch/
├── APPLICATION_GUIDE.md
├── Company_Role/
│   ├── Candidate_Resume_Company_Role.docx
│   ├── Candidate_Resume_Company_Role.pdf
│   ├── Candidate_Cover_Letter_Company_Role.docx
│   └── Candidate_Cover_Letter_Company_Role.pdf
└── _qa/
    └── rendered page images and audit reports
```

Exclude `_qa` and other temporary files from the delivery ZIP.

## Resume presentation

Use an ATS-readable Harvard-style layout:

- single column;
- black text on white;
- a conventional serif typeface such as Times New Roman;
- approximately 10–11 point body text;
- clear uppercase or small-caps section headings with restrained rules;
- consistent right-aligned dates where the document format supports them cleanly;
- 0.5–0.75 inch margins when needed to keep a strong one-page version readable;
- standard bullets and no decorative icons.

Keep name and contact information in the document body, not only in headers, text boxes, images, or shapes. Use real hyperlinks where practical, while preserving visible link labels.

Avoid:

- multi-column layouts;
- tables used for primary resume content;
- skill meters or star ratings;
- headshots, logos, colors, and background graphics;
- hidden keywords, white text, microscopic type, or repeated keyword lists;
- unexplained acronyms and dense walls of technology names.

## Resume content order

Choose order by candidate strength and role:

1. Name and contact.
2. Education for recent graduates, otherwise experience when stronger.
3. Technical or role-specific skills.
4. Professional experience.
5. Selected projects.
6. Relevant credentials or availability.

Consolidate similar mobile or web prototypes under one portfolio heading when this saves space and strengthens the narrative.

## Cover-letter presentation

Use a standard one-page business-letter layout:

- candidate header;
- date;
- recipient/company/location;
- `Re:` line with exact role and job ID when available;
- greeting;
- three to four paragraphs;
- closing and name.

Prefer 11-point serif text and approximately 0.8–1 inch margins. Keep enough whitespace for comfortable reading without pushing the signature to a second page.

## Application guide

Include:

- recommended application order;
- current canonical link for each role;
- a one-line positioning strategy;
- supported keywords to prioritize;
- explicit accuracy guardrails and hard-gate questions;
- reusable facts such as location, work authorization, education, schedule, and physical requirements only when verified;
- date-sensitive notes for licenses, availability, or credentials;
- a reminder to answer state-specific or insurance questions literally.

Do not include private working notes, confidence scores, rejected drafts, or unsupported claims.

## Render workflow

1. Generate DOCX.
2. Convert DOCX to PDF.
3. Render every PDF page to PNG.
4. Inspect every page visually at readable resolution.
5. Extract PDF text and confirm it is selectable and complete.
6. Make content or layout changes in the source builder.
7. Regenerate DOCX, PDF, and PNG after every final change.
8. Run the structural audit.

On Windows, a LibreOffice user-profile override must be a valid file URI. Build it with:

```python
Path(profile_directory).resolve().as_uri()
```

Do not assemble `file://C:\...` manually; that malformed URI can produce misleading `bootstrap.ini` errors.

## Structural QA

Check:

- expected role-folder count;
- exactly one resume and one cover letter in each required format;
- expected page counts;
- nonempty, extractable PDF text;
- matching DOCX/PDF stems;
- required contact fields;
- placeholder terms;
- tracked changes and comments;
- forbidden or unverified terms supplied for the candidate;
- stale PDF output after a DOCX change.

The bundled audit script performs the deterministic checks. Visual inspection and evidence verification remain mandatory.

## Final packaging

Retain both DOCX and PDF versions. Run `scripts/package_application_batch.py` to create one deterministic ZIP containing only final application files and the guide. Report any hard gates that still require the user's answer, such as passport status, travel, licensing, background checks, coursework, or driving-record questions.

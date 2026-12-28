# Documentation generator

These scripts rebuild the files in `docs/`:

- `MO Divorce Forms - Maintainer Guide.docx`, the plain-language guide for people who edit text
- `MO Divorce Forms - Variable Index.xlsx`, the index of screens, variables, documents and PDF fields

They need Python 3 with `pyyaml`, `openpyxl` and `python-docx`.

Run them from the repository root:

```bash
python3 docs/generator/extract.py docassemble/MODivorceForms /tmp/mo_docs.json
python3 docs/generator/build_xlsx.py /tmp/mo_docs.json "docs/MO Divorce Forms - Variable Index.xlsx"
python3 docs/generator/build_docx.py "docs/MO Divorce Forms - Variable Index.xlsx" "docs/MO Divorce Forms - Maintainer Guide.docx" docassemble/MODivorceForms "$(git branch --show-current)"
```

The Excel workbook is generated entirely from the YAML files and templates.
In the Word guide, line numbers and file sizes are computed from the files
when it is built, along with the "most widely used variables" table. The rest
of the guide, including section 9 ("Fixes made and remaining notes"), is text
written inside `build_docx.py`. Edit that text by hand when the interview changes.

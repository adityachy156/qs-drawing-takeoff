# Drawing-to-Excel workflow

1. Upload each drawing with the correct category.
2. The vision model returns a JSON extraction draft. DXF parsing can list dimension entities and text.
3. A QS checks the drawing units, scale, dimension strings, grids, levels, floor repetition, openings and sections.
4. Transfer verified dimensions to the takeoff input structure.
5. Add the reinforcement schedule/BBS. Geometry alone is insufficient to calculate steel accurately.
6. Run calculations and export the Excel workbook.
7. Review measurement rules, mix design, rates, taxes, wastage and project specifications before issuing.

## Recommended future enhancement
Build a drawing entity mapping interface: click/select extracted dimension lines and assign them to F1, C1, B1, S1, wall segments etc. Store each source drawing, page, entity handle, dimension value, confidence and reviewer approval. Add DXF geometry association, OCR confidence, floor-wise element IDs, openings deduction rules, BBS generator, labour productivity library and a full BOQ measurement sheet.

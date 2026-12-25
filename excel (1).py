from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

def build_excel(project, result):
    wb=Workbook(); ws=wb.active; ws.title="Summary"
    ws.append(["QS Drawing Takeoff — Quantity & Material Report"])
    ws.append(["Project",project.name]); ws.append(["Client",project.client]); ws.append(["Location",project.location])
    ws.append(["Floors above ground",project.floors]); ws.append([])
    ws.append(["Metric","Quantity","Unit"])
    for k,v in result.get("totals",{}).items():
        unit=""; label=k.replace("_"," ").title()
        if "cement" in k: unit="bags"
        elif "sand" in k or "aggregate" in k or "cft" in k: unit="CFT"
        elif "steel" in k: unit="kg"
        elif "brick" in k: unit="nos"
        elif "total" in k: unit="INR"
        ws.append([label,v,unit])
    def sheet(name,headers,rows):
        s=wb.create_sheet(name); s.append(headers)
        for row in rows: s.append(row)
        return s
    sheet("Concrete",["Code","Description","Wet Volume (CFT)","Dry Volume (CFT)","Cement (bags)","Sand (CFT)","Aggregate (CFT)","Mix Ratio"],
          [[x["code"],x["description"],x["wet_volume_cft"],x["dry_volume_cft"],x["cement_bags"],x["sand_cft"],x["aggregate_cft"],str(x["mix_ratio"])] for x in result.get("concrete",[])])
    sheet("Masonry",["Code","Wall Volume (CFT)","Brick Count","Wet Mortar (CFT)","Dry Mortar (CFT)","Cement (bags)","Sand (CFT)","Mortar Ratio"],
          [[x["code"],x["wall_volume_cft"],x["brick_count"],x["wet_mortar_cft"],x["dry_mortar_cft"],x["cement_bags"],x["sand_cft"],str(x["mortar_ratio"])] for x in result.get("masonry",[])])
    sheet("Steel",["Element","Diameter (mm)","Number of Bars","Cut Length (m)","Total Length (m)","Weight (kg)","Note"],
          [[x["element"],x["diameter_mm"],x["number_of_bars"],x["cut_length_m"],x["total_length_m"],x["weight_kg"],x["note"]] for x in result.get("steel",[])])
    sheet("BOQ",["Code","Description","Quantity","Unit","Measurement Note"],
          [[x["code"],x["description"],x["quantity"],x["unit"],x["note"]] for x in result.get("boq",[])])
    sheet("Rate Analysis",["Description","Quantity","Unit","Rate (INR)","Amount (INR)"],
          [[x["description"],x["quantity"],x["unit"],x["rate"],x["amount"]] for x in result.get("priced_boq",[])])
    s=wb.create_sheet("Assumptions"); s.append(["Parameter","Value"])
    for k,v in result.get("assumptions",{}).items(): s.append([k,str(v)])
    for sh in wb.worksheets:
        sh.freeze_panes="A2"; sh.auto_filter.ref=sh.dimensions
        for c in sh[1]:
            c.font=Font(bold=True,color="FFFFFF"); c.fill=PatternFill("solid",fgColor="174A6E")
            c.alignment=Alignment(wrap_text=True)
        for col in sh.columns:
            letter=get_column_letter(col[0].column)
            width=min(42,max(12,max((len(str(c.value or "")) for c in col),default=10)+2))
            sh.column_dimensions[letter].width=width
    bio=BytesIO(); wb.save(bio); bio.seek(0); return bio

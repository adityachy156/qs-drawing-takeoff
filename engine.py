from math import ceil

def _f(x): return float(x or 0)
def _add(rows, code, desc, qty, unit, note=""):
    rows.append({"code":code,"description":desc,"quantity":round(_f(qty),3),"unit":unit,"note":note})

def calculate(data):
    rows=[]; concrete=[]; masonry=[]; steel=[]
    assumptions=data.get("assumptions",{})
    dry_factor=_f(assumptions.get("dry_volume_factor",1.54))
    cement_bag_cft=_f(assumptions.get("cement_bag_volume_cft",1.25))
    concrete_ratio=assumptions.get("concrete_ratio",[1,1.5,3])
    mortar_ratio=assumptions.get("mortar_ratio",[1,6])
    wastage=_f(assumptions.get("wastage_percent",3))/100

    def concrete_item(code,name,wet_cft,ratio=None):
        ratio=ratio or concrete_ratio
        dry=wet_cft*dry_factor
        total=sum(map(_f,ratio))
        c=sand=agg=0
        if total:
            c=dry*_f(ratio[0])/total
            sand=dry*_f(ratio[1])/total
            agg=dry*_f(ratio[2])/total if len(ratio)>2 else 0
        item={"code":code,"description":name,"wet_volume_cft":round(wet_cft,3),
              "dry_volume_cft":round(dry,3),"cement_bags":round(c/cement_bag_cft*(1+wastage),2),
              "sand_cft":round(sand*(1+wastage),3),"aggregate_cft":round(agg*(1+wastage),3),
              "mix_ratio":ratio}
        concrete.append(item)
        _add(rows,code,name,wet_cft,"CFT","Dry volume and materials shown on Concrete sheet.")
    # Footings: count * L * B * thickness
    for i,x in enumerate(data.get("footings",[]),1):
        n=_f(x.get("count",1)); wet=n*_f(x.get("length_ft"))*_f(x.get("width_ft"))*_f(x.get("thickness_ft"))
        concrete_item(x.get("id",f"F{i}"),"Footing concrete",wet,x.get("mix_ratio"))
        if x.get("pcc_thickness_ft"):
            pcc=n*_f(x.get("length_ft"))*_f(x.get("width_ft"))*_f(x.get("pcc_thickness_ft"))
            concrete_item(f"PCC-{i}","Footing PCC",pcc,x.get("pcc_mix_ratio",[1,4,8]))
        if x.get("excavation_depth_ft"):
            ex=n*_f(x.get("excavation_length_ft",x.get("length_ft")))*_f(x.get("excavation_width_ft",x.get("width_ft")))*_f(x.get("excavation_depth_ft"))
            _add(rows,f"EX-F{i}","Footing excavation",ex,"CFT")
    # Columns
    for i,x in enumerate(data.get("columns",[]),1):
        wet=_f(x.get("count",1))*_f(x.get("width_ft"))*_f(x.get("depth_ft"))*_f(x.get("height_ft"))
        concrete_item(x.get("id",f"C{i}"),"Column concrete",wet,x.get("mix_ratio"))
    # Beams: dimensions must be net beam concrete dimensions as per chosen measurement convention
    for i,x in enumerate(data.get("beams",[]),1):
        wet=_f(x.get("count",1))*_f(x.get("width_ft"))*_f(x.get("depth_ft"))*_f(x.get("length_ft"))
        concrete_item(x.get("id",f"B{i}"),"Beam concrete",wet,x.get("mix_ratio"))
    # Slabs
    for i,x in enumerate(data.get("slabs",[]),1):
        wet=_f(x.get("count",1))*_f(x.get("length_ft"))*_f(x.get("width_ft"))*_f(x.get("thickness_ft"))
        concrete_item(x.get("id",f"S{i}"),"Slab concrete",wet,x.get("mix_ratio"))
    # Brick masonry: volume minus brick solid volume; nominal brick size entered in feet.
    for i,x in enumerate(data.get("brickwork",[]),1):
        wall=n=_f(x.get("count",1))
        gross=n*_f(x.get("length_ft"))*_f(x.get("height_ft"))*_f(x.get("thickness_ft"))
        openings=_f(x.get("opening_deduction_cft",0))
        net=max(0,gross-openings)
        brick_vol=_f(x.get("brick_length_ft",0.75))*_f(x.get("brick_width_ft",0.375))*_f(x.get("brick_height_ft",0.25))
        bricks=net/brick_vol if brick_vol else 0
        mortar=max(0,net-bricks*brick_vol)
        dry=mortar*_f(x.get("mortar_dry_factor",1.33))
        r=x.get("mortar_ratio",mortar_ratio); total=sum(map(_f,r))
        cement=dry*_f(r[0])/total if total else 0
        sand=dry*_f(r[1])/total if total else 0
        row={"code":x.get("id",f"BW{i}"),"wall_volume_cft":round(net,3),
             "brick_count":ceil(bricks*(1+wastage)),"wet_mortar_cft":round(mortar,3),
             "dry_mortar_cft":round(dry,3),"cement_bags":round(cement/cement_bag_cft*(1+wastage),2),
             "sand_cft":round(sand*(1+wastage),3),"mortar_ratio":r}
        masonry.append(row); _add(rows,row["code"],"Brick masonry",net,"CFT")
    # Reinforcement schedule/BBS: bar weight kg = d^2/162 * total length in metres
    for i,x in enumerate(data.get("reinforcement",[]),1):
        dia=_f(x.get("diameter_mm")); count=_f(x.get("number_of_bars",0)); length_m=_f(x.get("cut_length_m",0))
        total_len=count*length_m
        kg=(dia*dia/162)*total_len
        steel.append({"element":x.get("element",f"Bar item {i}"),"diameter_mm":dia,
                      "number_of_bars":int(count),"cut_length_m":length_m,
                      "total_length_m":round(total_len,3),"weight_kg":round(kg,2),
                      "note":"Cut length must include verified hooks, bends, laps and allowances."})
        _add(rows,f"STEEL-{i}",f"Reinforcement {dia:g} mm",kg,"kg")
    # Simple rate build-up on user-entered BOQ items
    priced=[]
    for x in data.get("rates",[]):
        q=_f(x.get("quantity")); rate=_f(x.get("rate"))
        priced.append({"description":x.get("description","Item"),"quantity":q,"unit":x.get("unit",""),
                       "rate":rate,"amount":round(q*rate,2)})
    grand=sum(x["amount"] for x in priced)
    totals={"concrete_wet_cft":round(sum(x["wet_volume_cft"] for x in concrete),3),
            "concrete_cement_bags":round(sum(x["cement_bags"] for x in concrete),2),
            "concrete_sand_cft":round(sum(x["sand_cft"] for x in concrete),3),
            "concrete_aggregate_cft":round(sum(x["aggregate_cft"] for x in concrete),3),
            "brick_count":sum(x["brick_count"] for x in masonry),
            "masonry_cement_bags":round(sum(x["cement_bags"] for x in masonry),2),
            "masonry_sand_cft":round(sum(x["sand_cft"] for x in masonry),3),
            "steel_kg":round(sum(x["weight_kg"] for x in steel),2),
            "priced_boq_total":round(grand,2)}
    return {"totals":totals,"concrete":concrete,"masonry":masonry,"steel":steel,"boq":rows,"priced_boq":priced,
            "assumptions":{"dry_volume_factor":dry_factor,"cement_bag_volume_cft":cement_bag_cft,
             "concrete_ratio_default":concrete_ratio,"mortar_ratio_default":mortar_ratio,
             "wastage_percent":wastage*100}}

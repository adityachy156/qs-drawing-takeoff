from decimal import Decimal, ROUND_HALF_UP


def _rounded(value):
    return float(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def calculate_site_clearance(data):
    wastage_percent = Decimal(str(data["wastage_percent"]))
    lines = []
    measured_total = Decimal(0)
    wastage_total = Decimal(0)

    for area in data["areas"]:
        conversion = Decimal("0.3048") if area["unit"] == "ft" else Decimal(1)
        length_m = Decimal(str(area["length"])) * conversion
        width_m = Decimal(str(area["width"])) * conversion
        measured_area = length_m * width_m * Decimal(area["quantity"])
        wastage_area = measured_area * wastage_percent / Decimal(100)
        measured_total += measured_area
        wastage_total += wastage_area
        lines.append({
            "name": area["name"],
            "floor_label": area["floor_label"],
            "room_label": area["room_label"],
            "length": area["length"],
            "width": area["width"],
            "quantity": area["quantity"],
            "input_unit": area["unit"],
            "measured_area_m2": _rounded(measured_area),
            "wastage_area_m2": _rounded(wastage_area),
            "total_area_m2": _rounded(measured_area + wastage_area),
            "formula": "length × width × quantity; feet converted to metres where applicable",
        })

    return {
        "calculation_type": "site_clearance",
        "output_unit": "m²",
        "wastage_percent": float(wastage_percent),
        "measured_area_m2": _rounded(measured_total),
        "wastage_area_m2": _rounded(wastage_total),
        "total_area_m2": _rounded(measured_total + wastage_total),
        "formula": "sum(length × width × quantity), converted to m², plus stated wastage",
        "lines": lines,
        "review_note": "Area is based only on user-entered dimensions; verify boundaries and exclusions.",
    }

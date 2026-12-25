import os, json, re, base64
from pathlib import Path

PROMPT="""Act as a drawing-reading assistant for a quantity surveyor. Extract only visible,
explicitly dimensioned information from this drawing. Return JSON: drawing_category,
drawing_title, units, scale, grids, elements (array). Each element should include
id, type, count, length, width, depth_or_thickness, height, unit, dimensions_source,
confidence, notes. Also return text_notes. Never infer hidden dimensions, reinforcement,
bar diameters, spacing, cover, hooks, laps or structural sizes. Use null for unreadable
data. Separate printed dimensions from scale-derived estimates. Mark all uncertain values.
This is draft extraction and must be checked by a human."""
def analyze(path:Path, category:str):
    if path.suffix.lower()==".dxf":
        try:
            import ezdxf
            doc=ezdxf.readfile(path); m=doc.modelspace()
            texts=[]
            for e in m.query("TEXT MTEXT"):
                try: texts.append(e.dxf.text if e.dxftype()=="TEXT" else e.text)
                except: pass
            dims=[]
            for e in m.query("DIMENSION"):
                try: dims.append({"measurement":float(e.get_measurement()),"text":e.dxf.text})
                except: pass
            return {"method":"DXF parser","review_required":True,"result":{"drawing_category":category,
                    "units":"check DXF INSUNITS","text_notes":texts[:500],"dimension_entities":dims,
                    "elements":[],"notes":["DXF dimensions/entities extracted where available. Map geometry to building elements and verify units."]}}
        except Exception as e:
            return {"method":"DXF fallback","review_required":True,"error":str(e),"result":{"elements":[]}}
    key=os.getenv("OPENAI_API_KEY")
    if not key:
        return {"method":"text fallback","review_required":True,
                "result":{"drawing_category":category,"elements":[],
                "notes":["AI key not configured. This file is stored; dimension extraction unavailable."]}}
    try:
        from openai import OpenAI
        if path.suffix.lower()==".pdf":
            import fitz
            doc=fitz.open(path); pix=doc[0].get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
            raw=pix.tobytes("png"); mime="image/png"
        else:
            raw=path.read_bytes(); mime="image/jpeg" if path.suffix.lower() in (".jpg",".jpeg") else "image/png"
        url=f"data:{mime};base64,"+base64.b64encode(raw).decode()
        c=OpenAI(api_key=key)
        r=c.responses.create(model=os.getenv("OPENAI_MODEL","gpt-4.1-mini"),
            input=[{"role":"user","content":[{"type":"input_text","text":PROMPT+" Drawing category: "+category},
            {"type":"input_image","image_url":url}]}])
        match=re.search(r"\{.*\}",r.output_text,re.S)
        if not match: raise ValueError("No JSON in AI response")
        return {"method":"vision AI","review_required":True,"result":json.loads(match.group())}
    except Exception as e:
        return {"method":"AI error","review_required":True,"error":str(e),"result":{"elements":[]}}

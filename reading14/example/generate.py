#!/usr/bin/env python3
"""Reproducibly generate the UTF-8 fictional optics/sensor corpus (no randomness)."""
import hashlib, json
from pathlib import Path

HERE=Path(__file__).parent
FACTS=[
 ("棱镜传感器A","产生峰值波长","510 nm",["入射角20°"],"在入射角20°时，棱镜传感器A产生峰值波长510 nm。"),
 ("Sensor B","has response time","8 ms",["at 22 °C"],"At 22 °C, Sensor B has a response time of 8 ms."),
 ("Capteur C","présente une sensibilité","2,4 V/lux",["sous lumière verte"],"Sous lumière verte, le capteur C présente une sensibilité de 2,4 V/lux."),
 ("Sensor D","reports noise floor","-62 dBV",["bandwidth 1 kHz"],"With a 1 kHz bandwidth, Sensor D reports a noise floor of -62 dBV."),
 ("光纤探头E","弯曲损耗为","0.7 dB",["弯曲半径15 mm"],"弯曲半径为15 mm时，光纤探头E的弯曲损耗为0.7 dB。"),
 ("Detector F","detects irradiance down to","3 µW/cm²",["blue channel"],"In the blue channel, Detector F detects irradiance down to 3 µW/cm²."),
 ("センサーG","示す直線性誤差","1.2 %",["0–100 lx"],"0–100 lxの範囲で、センサーGは1.2 %の直線性誤差を示す。"),
 ("Interferometer H","shows fringe visibility","0.81",["path difference 2 mm"],"At a path difference of 2 mm, Interferometer H shows fringe visibility of 0.81."),
 ("Sensor I","saturates at","4.6 V",["gain 10"],"At gain 10, Sensor I saturates at 4.6 V."),
 ("探测器J","暗电流为","12 nA",["偏置5 V"],"偏置为5 V时，探测器J的暗电流为12 nA。"),
 ("Sensor K","has field of view","38°",["horizontal axis"],"On the horizontal axis, Sensor K has a field of view of 38°."),
 ("Photodiode L","reaches quantum efficiency","73 %",["wavelength 650 nm"],"At 650 nm, Photodiode L reaches a quantum efficiency of 73 %."),
 ("传感器M","输出漂移为","0.3 mV/min",["预热10 min后"],"预热10 min后，传感器M的输出漂移为0.3 mV/min。"),
 ("Sensor N","resolves pulse spacing","25 µs",["threshold 0.9 V"],"With a 0.9 V threshold, Sensor N resolves a pulse spacing of 25 µs."),
 ("Канал O","имеет коэффициент усиления","6 дБ",["частота 2 кГц"],"На частоте 2 кГц канал O имеет коэффициент усиления 6 дБ."),
 ("Sensor P","measures reflectance","0.42",["matte target","distance 30 cm"],"For a matte target at 30 cm, Sensor P measures a reflectance of 0.42."),
 ("偏振计Q","消光比为","120:1",["波片角度45°"],"波片角度为45°时，偏振计Q的消光比为120:1。"),
 ("Sensor R","retains calibration offset","-0.06 V",["after three cycles"],"After three thermal cycles, Sensor R retains a calibration offset of -0.06 V."),
 ("Lidar S","returns range","7.5 m",["white panel","indoor"],"Indoors with a white panel, Lidar S returns a range of 7.5 m."),
 ("传感器T","采样频率为","400 Hz",["低功耗模式"],"在低功耗模式下，传感器T的采样频率为400 Hz。"),
]

def main():
    lines=["【完全合成的虚构非生物光学/传感器材料；仅供工具测试】",""]
    lines += [f"{i}. {x[4]}" for i,x in enumerate(FACTS,1)]
    text="\n\n".join(lines)+"\n"
    source=HERE/"source.txt"; source.write_text(text,encoding="utf-8")
    sid="source:sha256:"+hashlib.sha256(source.read_bytes()).hexdigest()
    rows=[]
    for i,(sub,rel,obj,scope,quote) in enumerate(FACTS,1):
        row={"synthetic":True,"assertion":{"subject":sub,"relation":rel,"object":obj,"scope":scope,"kind":"observation"},
             "evidence":[{"source_id":sid,"quote":quote,"locator":{"file":"source.txt","paragraph":i+1},"support_direction":"supports"}],
             "source":{"title":"虚构多语言光学传感器测试集","authors":["Synthetic Fixture Generator"],"year":2026,"version":"1.0","identifiers":{}},
             "nanopub_publication":{"created_at":"2026-01-01T00:00:00Z","created_by":"generate.py","version":"1.0"},
             "uncertainty":{"level":"low","reasons":["synthetic: statement is copied exactly from the generated fictional source"]}}
        tup=[sub,rel,obj,scope,"observation",[[sid,quote,{"file":"source.txt","paragraph":i+1},"supports"]],[]]
        row["id"]="nano:sha256:"+hashlib.sha256(json.dumps(tup,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        rows.append(row)
    (HERE/"nanopublications.json").write_text(json.dumps({"nanopublications":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("generated 20 synthetic assertions")

if __name__=="__main__": main()

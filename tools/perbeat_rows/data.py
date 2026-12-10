"""Distance-per-wingbeat (H = V / (f * b)) reference set for the PR169 consistency check.

Sources:
  P1990  Pennycuick 1990, Table 3 (H as printed)
  P1996  Pennycuick 1996, Table 2 (H as printed)
  P2001  Pennycuick 2001, Tables 1-2 (equivalent airspeed, equivalent frequency, span)
  BB     Bruderer et al. 2010 Tables 1-2 (f_sl) x Bruderer & Boldt 2001 Tables 1, 3 (EqVa, span)
"""
import csv

# (species, source, f_Hz, V_ms, span_m, H_printed or None)
P1990 = [  # species, f, V, b, H
("Puffin",9.18,17.6,0.549,3.50),("Common guillemot",8.69,19.1,0.707,3.11),("Razorbill",9.08,16.0,0.661,2.66),
("Great skua",3.93,14.9,1.37,2.77),("Arctic skua",3.61,13.3,1.05,3.51),("Kittiwake",3.18,13.1,0.965,4.27),
("Great black-backed gull",2.90,13.0,1.65,2.72),("Herring gull",3.05,9.9,1.36,2.39),("Laughing gull",2.74,9.5,1.03,3.37),
("Royal tern",3.12,10.0,1.15,2.79),("Black skimmer",3.36,9.9,0.990,2.98),("Fulmar",4.58,13.0,1.13,2.51),
("Northern gannet",3.53,14.9,1.85,2.28),("Double-crested cormorant",5.03,14.5,1.16,2.48),("Shag",5.35,15.4,1.04,2.77),
("Brown pelican",3.01,10.1,2.26,1.49),("Magnificent frigatebird",2.24,9.3,2.29,1.81),("Roseate spoonbill",3.90,11.9,1.25,2.44),
("White ibis",4.65,12.9,0.951,2.92),("Great white heron",2.68,11.0,1.91,2.15),("Great blue heron",2.55,9.4,1.76,2.10),
("Great egret",2.79,10.6,1.34,2.84),("Little blue heron",3.63,8.8,0.980,2.47),("Turkey vulture",2.99,10.6,1.75,2.03),
("Black vulture",4.53,10.8,1.38,1.73),("Bald eagle",2.72,11.2,2.24,1.84),("American kestrel",5.70,9.1,0.502,3.19),
("Osprey",3.31,10.6,1.59,2.01),("Northern flicker",9.19,12.7,0.510,2.71),("Tree swallow",8.72,11.3,0.320,4.06),
]
P1996 = [
("Wandering albatross",2.49,15.0,3.01,2.00),("Black-browed albatross",2.97,13.3,2.19,2.04),("Giant petrel",3.14,15.2,1.98,2.44),
("Cape pigeon",5.61,12.3,0.875,2.51),("Dove prion",5.42,11.1,0.635,3.23),("Wilson's storm-petrel",7.65,10.4,0.396,3.43),
]
P2001 = [  # species, fe, Ve, b
("Hooded crow",3.84,10.5,0.925),("Starling",10.6,17.3,0.384),("Chaffinch",18.2,15.3,0.262),("Common buzzard",3.63,9.31,1.29),
("Sparrowhawk",5.10,8.72,0.611),("Red kite",2.88,7.90,1.50),("Grey heron",2.90,11.0,1.60),("Mute swan",3.38,16.0,2.31),
("Wigeon",6.83,17.1,0.822),("Eider",6.47,20.2,0.978),("Great cormorant",4.83,15.0,1.35),("Wood pigeon",5.61,15.4,0.751),
("Black-headed gull",3.27,10.1,0.963),("Common gull",2.98,11.6,1.10),("Herring gull (Falsterbo)",3.13,11.8,1.35),
("Great black-backed gull (Falsterbo)",2.91,12.8,1.66),
]
# Bruderer et al. 2010 f_sl (radar or cine, non-released row) x Bruderer & Boldt 2001 EqVa and span
BB = [  # species, f_sl, EqVa, b, flight type
("Phalacrocorax carbo",5.0,16.7,1.450,"cont"),("Nycticorax nycticorax",2.7,11.2,1.085,"cont"),("Ardea cinerea",2.5,11.2,1.850,"cont"),
("Ardea purpurea",3.0,10.8,1.350,"cont"),("Ciconia ciconia",2.3,9.1,1.600,"cont"),("Platalea leucorodia",2.7,14.1,1.225,"cont"),
("Phoenicopterus ruber",4.3,15.2,1.525,"cont"),("Anas platyrhynchos",6.0,21.4,0.895,"cont"),("Anas acuta",8.0,13.3,0.875,"cont"),
("Mergus merganser",7.7,21.2,0.895,"cont"),("Pernis apivorus",3.2,10.2,1.300,"soar"),("Milvus migrans",3.1,11.5,1.700,"soar"),
("Circus aeruginosus",3.2,9.7,1.225,"soar"),("Circus macrourus",3.2,8.5,1.075,"soar"),("Accipiter nisus",5.0,9.8,0.625,"soar"),
("Accipiter brevipes",4.8,10.8,0.700,"soar"),("Buteo buteo buteo",3.4,9.6,1.205,"soar"),("Buteo buteo vulpinus",2.9,11.1,1.188,"soar"),
("Pandion haliaetus",3.0,11.4,1.575,"soar"),("Falco naumanni",4.9,11.3,0.650,"flapglide"),("Falco tinnunculus",4.9,12.3,0.755,"flapglide"),
("Falco vespertinus",5.1,12.8,0.720,"flapglide"),("Falco subbuteo",5.0,11.3,0.870,"flapglide"),("Falco eleonorae",5.1,12.8,1.200,"flapglide"),
("Falco concolor",4.4,15.2,0.975,"flapglide"),("Falco biarmicus",4.2,11.1,1.025,"flapglide"),("Falco peregrinus",4.9,12.1,1.025,"flapglide"),
("Falco pelegrinoides",4.7,14.4,0.900,"flapglide"),("Cursorius cursor",5.0,15.1,0.540,"cont"),("Glareola pratincola",5.2,12.1,0.625,"cont"),
("Glareola nordmanni",5.0,11.3,0.640,"cont"),("Vanellus vanellus",4.9,11.9,0.845,"cont"),("Philomachus pugnax",6.6,13.6,0.530,"cont"),
("Gallinago gallinago",6.7,15.5,0.455,"cont"),("Numenius arquata",5.1,13.2,0.900,"cont"),("Larus ridibundus",3.3,11.2,1.050,"flapglide"),
("Larus canus",2.7,11.1,1.200,"flapglide"),("Larus fuscus",2.7,11.9,1.425,"flapglide"),("Larus cachinnans",2.7,14.0,1.490,"flapglide"),
("Chlidonias leucopterus",4.4,12.0,0.650,"flapglide"),("Pterocles coronatus",6.7,16.9,0.565,"cont"),("Pterocles orientalis",5.4,18.3,0.715,"cont"),
("Columba livia",4.8,17.5,0.665,"cont"),("Columba palumbus",4.8,17.6,0.775,"cont"),("Asio flammeus",3.2,8.4,1.025,"flapglide"),
("Caprimulgus ruficollis",7.4,8.9,0.665,"flapglide"),("Apus melba",5.5,12.6,0.570,"flapglide"),("Apus apus",7.0,10.6,0.450,"flapglide"),
("Apus pallidus",7.8,10.5,0.440,"flapglide"),("Merops apiaster",6.2,12.2,0.465,"flapglide"),("Upupa epops",5.0,10.8,0.440,"flapglide"),
("Garrulus glandarius",4.0,12.9,0.550,"flapglide"),("Corvus monedula",4.9,14.7,0.705,"flapglide"),("Corvus frugilegus",3.8,13.0,0.900,"flapglide"),
("Corvus corone",3.5,9.9,0.985,"flapglide"),("Corvus ruficollis",3.8,14.3,1.160,"flapglide"),("Corvus corax",3.7,14.1,1.350,"flapglide"),
("Alauda arvensis",9.9,12.7,0.330,"passerine"),("Riparia riparia",9.4,11.3,0.278,"passerine"),("Ptyonoprogne rupestris",7.2,9.9,0.333,"passerine"),
("Hirundo rustica",7.1,11.3,0.333,"passerine"),("Hirundo daurica",7.0,11.6,0.330,"passerine"),("Delichon urbica",8.2,11.0,0.275,"passerine"),
("Anthus trivialis",14.0,12.0,0.260,"passerine"),("Anthus pratensis",14.7,10.5,0.235,"passerine"),("Motacilla flava",16.5,12.7,0.250,"passerine"),
("Motacilla alba",15.8,13.0,0.275,"passerine"),("Oenanthe oenanthe",14.9,12.8,0.290,"passerine"),("Turdus pilaris",7.2,12.4,0.405,"passerine"),
("Turdus philomelos",10.5,11.7,0.345,"passerine"),("Turdus viscivorus",7.5,12.4,0.448,"passerine"),("Sturnus vulgaris",9.7,12.4,0.395,"passerine"),
("Fringilla coelebs",16.6,12.8,0.265,"passerine"),("Fringilla montifringilla",10.6,11.6,0.255,"passerine"),("Carduelis carduelis",16.3,12.8,0.233,"passerine"),
("Carduelis spinus",12.4,12.4,0.215,"passerine"),("Carduelis cannabina",14.1,15.7,0.233,"passerine"),
]

# Pennycuick 1990 Table 3 code letter: share of observations flap-gliding or bounding rather than
# flapping continuously. A = 0-5 %, B = 5-25 %, C = 25-50 %, D = 50-75 %, E = 75-95 %, F = 95-100 %.
FLAP_1990 = {
"Puffin":"A","Common guillemot":"A","Razorbill":"A","Great skua":"A","Arctic skua":"B","Kittiwake":"A",
"Great black-backed gull":"B","Herring gull":"B","Laughing gull":"C","Royal tern":"B","Black skimmer":"A","Fulmar":"D",
"Northern gannet":"E","Double-crested cormorant":"A","Shag":"A","Brown pelican":"F","Magnificent frigatebird":"E",
"Roseate spoonbill":"C","White ibis":"E","Great white heron":"A","Great blue heron":"A","Great egret":"A",
"Little blue heron":"A","Turkey vulture":"F","Black vulture":"F","Bald eagle":"F","American kestrel":"E","Osprey":"C",
"Northern flicker":"F","Tree swallow":"C",
}
assert set(FLAP_1990) == {r[0] for r in P1990}

rows = []
for s,f,V,b,H in P1990: rows.append(dict(species=s,source="Pennycuick 1990",f=f,V=V,b=b,H=H,H_calc=V/(f*b),flap_1990=FLAP_1990[s]))
for s,f,V,b,H in P1996: rows.append(dict(species=s,source="Pennycuick 1996",f=f,V=V,b=b,H=H,H_calc=V/(f*b)))
for s,f,V,b in P2001: rows.append(dict(species=s,source="Pennycuick 2001",f=f,V=V,b=b,H=None,H_calc=V/(f*b)))
for s,f,V,b,t in BB: rows.append(dict(species=s,source="Bruderer 2010 x Bruderer & Boldt 2001",f=f,V=V,b=b,H=None,H_calc=V/(f*b),type=t))
for r in rows: r["H_use"] = r["H"] if r["H"] is not None else round(r["H_calc"],2)

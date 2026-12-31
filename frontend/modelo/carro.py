"""Modela el carro de Verificarro y lo guarda en src/carro/carro.bin.

    blender -b -P modelo/carro.py

Es un sedán cuadrado inventado. x va al frente, y a la izquierda del conductor, z arriba; en metros.
Cada cara pertenece a una pieza (PIEZAS): la página pinta por pieza, así que el orden de esa lista no se cambia.
"""
import gzip
import math
import struct
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

PIEZAS = [
    'cofre', 'cajuela', 'techo', 'puertaDelIzq', 'puertaDelDer', 'puertaTraIzq', 'puertaTraDer', 'salpicaderaIzq', 'salpicaderaDer',
    'costadoIzq', 'costadoDer', 'frente', 'parabrisas', 'medallon', 'cristales', 'faros', 'calaveras', 'defensas', 'negro', 'llanta', 'rin',
    'placa', 'parrilla', 'cuartos',
]
N = {nombre: i for i, nombre in enumerate(PIEZAS)}
RUEDAS, RADIO, ARCO = (1.24, -1.2), 0.325, 0.385
AQUI = Path(__file__).resolve().parent
DATO = 'pieza'


def suave(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def entre(puntos, x):
    for (x0, y0), (x1, y1) in zip(puntos, puntos[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * suave(0, 1, (x - x0) / (x1 - x0))
    return puntos[-1][1]


def malla(anillos, rejilla=False):
    """Une anillos con el mismo número de puntos. Con `rejilla`, las tapas van en tiras de lado a lado: se cortan parejo."""
    bm = bmesh.new()
    v = [[bm.verts.new(p) for p in a] for a in anillos]
    n = len(v[0])
    for a, b in zip(v, v[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    for tapa in (v[0], v[-1]):
        if rejilla:
            for k in range(n // 2 - 1):
                bm.faces.new((tapa[k], tapa[k + 1], tapa[n - 2 - k], tapa[n - 1 - k]))
        else:
            bm.faces.new(tapa)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


# --- Parte baja -------------------------------------------------------------------------------------------------------
ALTO = [(-2.02, 0.90), (-1.3, 0.945), (0.0, 0.93), (0.95, 0.905), (2.02, 0.775)]


def seccion(x, meter=0.0):
    ancho = 0.835 * (1 - 0.055 * abs(x / 2) ** 4) - meter
    piso, alto = 0.235 + meter * 0.6 + 0.05 * suave(1.6, 2.0, abs(x)), entre(ALTO, x) - meter
    r, medio = 0.055, 0.56
    def lado(z):
        return ancho - (0.045 * ((medio - z) / (medio - piso)) ** 2 if z < medio else 0.05 * ((z - medio) / (alto - medio)) ** 2)
    pts = [(lado(piso + r) - r, piso)]
    for i in range(1, 5):
        g = math.pi / 2 * i / 4
        pts.append((lado(piso + r) - r + r * math.sin(g), piso + r - r * math.cos(g)))
    for i in range(1, 9):
        z = piso + r + (alto - 2 * r - piso) * i / 9
        pts.append((lado(z), z))
    for i in range(6):
        g = math.pi / 2 * i / 5
        pts.append((lado(alto - r) - r + r * math.cos(g), alto - r + r * math.sin(g)))
    orilla = pts[-1][0]
    for i in range(1, 6):
        y = orilla * (1 - i / 6)
        pts.append((y, alto + 0.03 * (1 - (y / orilla) ** 2)))
    pts = pts + [(0.02, alto + 0.03)]
    pts = pts + [(-y, z) for y, z in reversed(pts)]
    def punto(y, z):
        inclina = -0.13 * (z - 0.24) * suave(1.5, 2.0, x) + 0.07 * (z - 0.24) * suave(-1.5, -2.0, x)
        nariz = -0.09 * (y / 0.8) ** 2 * suave(1.4, 2.0, x) + 0.05 * (y / 0.8) ** 2 * suave(-1.4, -2.0, x)
        return Vector((x + inclina + nariz, y, z))
    return [punto(y, z) for y, z in pts]


def parte_baja():
    r, largo = 0.075, 2.02
    puntas = [(largo - r + r * math.sin(math.pi / 2 * i / 5), r * (1 - math.cos(math.pi / 2 * i / 5))) for i in range(1, 6)]
    est = [(-x, m) for x, m in reversed(puntas)] + [(-largo + r + (2 * largo - 2 * r) * i / 36, 0.0) for i in range(37)] + puntas
    bm = malla([seccion(x, m) for x, m in est], rejilla=True)
    me = bpy.data.meshes.new('baja')
    bm.to_mesh(me)
    ob = bpy.data.objects.new('baja', me)
    bpy.context.collection.objects.link(ob)
    for x in RUEDAS:
        for s in (1, -1):
            bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=ARCO, depth=0.6, location=(x, s * 0.82, RADIO - 0.01), rotation=(math.pi / 2, 0, 0))
            c = bpy.context.object
            m = ob.modifiers.new('arco', 'BOOLEAN')
            m.object, m.operation, m.solver = c, 'DIFFERENCE', 'EXACT'
            c.hide_set(True)
    listo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    bm = bmesh.new()
    bm.from_mesh(listo)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    return bm


# --- Cabina -----------------------------------------------------------------------------------------------------------
def cabina():
    def anillo(z, meter=0.0):
        t = (z - 0.86) / (1.40 - 0.86)
        fr, tr = 1.06 - 0.66 * t - meter, -1.36 + 0.42 * t + meter
        an, r = 0.755 - 0.145 * t - 0.02 * (t * (1 - t)) - meter, 0.075
        pts = []
        for i in range(13):
            y = (an - r) * (2 * i / 12 - 1)
            pts.append((fr - 0.085 * (y / an) ** 2, y))
        def esquina(cx, cy, g0):
            return [(cx + r * math.cos(g0 + math.pi / 2 * i / 5), cy + r * math.sin(g0 + math.pi / 2 * i / 5)) for i in range(1, 5)]
        base = fr - 0.085 * ((an - r) / an) ** 2
        pts += esquina(base - r, an - r, 0)
        x0, x1 = base - r, tr + 0.05 + r
        pts += [(x0 + (x1 - x0) * i / 12, an) for i in range(13)]
        pts += esquina(x1, an - r, math.pi / 2)
        for i in range(13):
            y = (an - r) * (1 - 2 * i / 12)
            pts.append((tr + 0.05 * (y / an) ** 2, y))
        pts += esquina(x1, -(an - r), math.pi)
        pts += [(x1 + (x0 - x1) * i / 12, -an) for i in range(13)]
        pts += esquina(x0, -(an - r), 3 * math.pi / 2)
        return [Vector((x, y, z)) for x, y in pts]
    r = 0.06
    anillos = [anillo(0.86 + (1.40 - r - 0.86) * i / 6) for i in range(7)]
    for i in range(1, 6):
        g = math.pi / 2 * i / 5
        anillos.append(anillo(1.40 - r + r * math.sin(g), r * (1 - math.cos(g)) * 1.1))
    ult, centro = anillos[-1], Vector((-0.22, 0, 1.40))
    for k in (0.8, 0.55, 0.28):
        anillos.append([centro + (p - centro) * k + Vector((0, 0, 0.022 * (1 - k * k))) for p in ult])
    return malla(anillos)


# --- Cortes y piezas --------------------------------------------------------------------------------------------------
def cortar(bm, punto, normal, cuales):
    caras = [f for f in bm.faces if cuales(f.calc_center_median(), f.normal)]
    geo = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + caras
    bmesh.ops.bisect_plane(bm, geom=geo, plane_co=punto, plane_no=normal, dist=0.002)


def linea(bm, a, b, cuales):
    """Corta por la recta que pasa por (x, z) = a y b, vista de lado."""
    (x0, z0), (x1, z1) = a, b
    cortar(bm, (x0, 0, z0), Vector((z1 - z0, 0, -(x1 - x0))).normalized(), cuales)


def a_la_derecha(a, b, x, z):
    """x queda delante de la recta a-b."""
    (x0, z0), (x1, z1) = a, b
    return x > x0 + (x1 - x0) * (z - z0) / (z1 - z0)


PUERTA_DEL = ((0.83, 0.24), (0.90, 0.95))
PUERTA_MED = ((-0.06, 0.24), (-0.10, 0.95))
PUERTA_TRA = ((-0.76, 0.24), (-1.02, 0.95))


def clasificar_baja(bm):
    dato = bm.faces.layers.int.new(DATO)
    lado = lambda c, n: abs(n.y) > 0.55 and abs(c.x) < 1.95
    arriba = lambda c, n: n.z > 0.75 and c.z > 0.7
    frente = lambda c, n: c.x > 1.6
    atras = lambda c, n: c.x < -1.6
    for recta in (PUERTA_DEL, PUERTA_MED, PUERTA_TRA):
        linea(bm, *recta, lado)
    for z in (0.315, 0.52, 0.575):
        cortar(bm, (0, 0, z), (0, 0, 1), lado)
    for x in (1.0, 1.90, -1.42):
        cortar(bm, (x, 0, 0), (1, 0, 0), arriba)
    for y in (0.7, -0.7):
        cortar(bm, (0, y, 0), (0, 1, 0), arriba)
    for y in (0.7, -0.7):
        cortar(bm, (0, y, 0), (0, 1, 0), lambda c, n: c.x < -1.8 and c.z > 0.78)
    for z in (0.30, 0.51, 0.565, 0.70):
        cortar(bm, (0, 0, z), (0, 0, 1), frente)
    for z in (0.30, 0.51, 0.575, 0.80):
        cortar(bm, (0, 0, z), (0, 0, 1), atras)
    for x in (1.66, 1.80):
        cortar(bm, (x, 0, 0), (1, 0, 0), frente)
    for x in (-1.63, -1.86):
        cortar(bm, (x, 0, 0), (1, 0, 0), atras)
    for y in (0.36, 0.41, 0.66):
        for s in (1, -1):
            cortar(bm, (0, s * y, 0), (0, 1, 0), lambda c, n: abs(n.x) > 0.6 and abs(c.x) > 1.8)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    for f in bm.faces:
        c, n = f.calc_center_median(), f.normal
        izq, y = c.y > 0, abs(c.y)
        en_arco = any(math.hypot(c.x - x, c.z - RADIO + 0.01) < ARCO + 0.004 for x in RUEDAS) and c.z < RADIO + ARCO
        if en_arco or (c.z < 0.245) or (n.z < -0.6 and c.z < 0.35):
            p = 'negro'
        elif 0.30 < c.z < 0.51 and (c.x > 1.66 or c.x < -1.63):
            p = 'defensas'
        elif c.x > 1.80 and 0.565 < c.z < 0.70 and (y > 0.41 or c.x < 1.9):
            p = 'faros' if y < 0.66 and abs(n.x) > 0.6 else 'cuartos'
        elif c.x > 1.88 and 0.565 < c.z < 0.70 and y < 0.36:
            p = 'parrilla'
        elif c.x < -1.86 and 0.575 < c.z < 0.80 and y > 0.41:
            p = 'calaveras'
        elif c.z < 0.315:
            p = 'negro'
        elif n.z > 0.75 and c.z > 0.7 and y < 0.7 and 1.0 < c.x < 1.90:
            p = 'cofre'
        elif (n.z > 0.75 and c.z > 0.7 and y < 0.7 and c.x < -1.42) or (c.x < -1.86 and c.z > 0.51 and (y < 0.41 or (c.z > 0.8 and y < 0.7))):
            p = 'cajuela'
        elif 0.52 < c.z < 0.575 and abs(n.y) > 0.55 and abs(c.x) < 1.9:
            p = 'negro'
        elif c.x > 1.80:
            p = 'frente'
        elif a_la_derecha(*PUERTA_DEL, c.x, c.z) or (c.z > 0.9 and c.x > 0.89):
            p = 'salpicadera' + ('Izq' if izq else 'Der')
        elif a_la_derecha(*PUERTA_MED, c.x, c.z):
            p = 'puertaDel' + ('Izq' if izq else 'Der')
        elif a_la_derecha(*PUERTA_TRA, c.x, c.z):
            p = 'puertaTra' + ('Izq' if izq else 'Der')
        else:
            p = 'costado' + ('Izq' if izq else 'Der')
        f[dato] = N[p]


VENT = {'abajo': 0.965, 'arriba': 1.315}
POSTE_A = ((0.80, 0.965), (0.36, 1.315))
POSTE_B1, POSTE_B2 = ((-0.055, 0.965), (-0.055, 1.315)), ((-0.125, 0.965), (-0.125, 1.315))
POSTE_C = ((-1.02, 0.965), (-0.79, 1.315))


def clasificar_cabina(bm):
    dato = bm.faces.layers.int.new(DATO)
    lado = lambda c, n: abs(n.y) > 0.7
    punta = lambda c, n: abs(n.x) > 0.35 and abs(n.y) < 0.6
    for recta in (POSTE_A, POSTE_B1, POSTE_B2, POSTE_C):
        linea(bm, *recta, lado)
    for z in VENT.values():
        cortar(bm, (0, 0, z), (0, 0, 1), lambda c, n: abs(n.z) < 0.8)
    for s in (1, -1):
        # Los postes van inclinados: el parabrisas es más ancho abajo.
        cortar(bm, (0, s * 0.665, 0.965), Vector((0, 1, s * 0.29)).normalized(), punta)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        c, n = f.calc_center_median(), f.normal
        dentro = VENT['abajo'] < c.z < VENT['arriba']
        p = 'techo'
        if dentro and abs(n.y) > 0.7:
            delante = not a_la_derecha(*POSTE_A, c.x, c.z) and a_la_derecha(*POSTE_B1, c.x, c.z)
            detras = not a_la_derecha(*POSTE_B2, c.x, c.z) and a_la_derecha(*POSTE_C, c.x, c.z)
            if delante or detras:
                p = 'cristales'
        elif dentro and abs(n.x) > 0.35 and abs(c.y) < 0.665 - 0.29 * (c.z - 0.965):
            p = 'parabrisas' if n.x > 0 else 'medallon'
        f[dato] = N[p]


HUNDIR = {'parabrisas': -0.010, 'medallon': -0.010, 'cristales': -0.012, 'defensas': 0.035, 'parrilla': -0.02, 'faros': -0.006, 'calaveras': 0.006, 'cuartos': -0.004}


def juntas(bm, ancho=0.012):
    """Marca el borde de cada pieza: ahí la página dibuja la junta."""
    dato = bm.faces.layers.int[DATO]
    orilla = bm.verts.layers.float.new('orilla')
    for p in sorted({f[dato] for f in bm.faces}):
        caras = [f for f in bm.faces if f[dato] == p]
        bmesh.ops.inset_region(bm, faces=caras, thickness=ancho, depth=HUNDIR.get(PIEZAS[p], 0), use_even_offset=False, use_boundary=False)
    bm.verts.ensure_lookup_table()
    borde = [v for v in bm.verts if len({f[dato] for f in v.link_faces}) > 1]
    bm.normal_update()
    for v in borde:
        v[orilla] = 1.0
        v.co -= v.normal * 0.008


# --- Lo demás ---------------------------------------------------------------------------------------------------------
def caja(medidas, lugar, pieza, bisel=0.012, giro=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=medidas, verts=bm.verts)
    if bisel:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bisel, segments=3, affect='EDGES', profile=0.5)
    m = Matrix.Translation(lugar) @ (giro.to_4x4() if giro else Matrix())
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    return marcar(bm, pieza)


def marcar(bm, pieza):
    dato = bm.faces.layers.int.get(DATO) or bm.faces.layers.int.new(DATO)
    if not bm.verts.layers.float.get('orilla'):
        bm.verts.layers.float.new('orilla')
    for f in bm.faces:
        f[dato] = N[pieza]
    return bm


def rueda(x, s):
    """Perfil girado: llanta, y tapón de rin con ocho ventanas."""
    perfil = [(0.18, -0.10), (0.285, -0.10), (0.312, -0.085), (RADIO, -0.05), (RADIO, 0.05), (0.312, 0.085), (0.285, 0.10), (0.215, 0.098),
              (0.205, 0.085), (0.198, 0.092), (0.172, 0.094), (0.118, 0.090), (0.085, 0.096), (0.045, 0.104), (0.012, 0.106)]
    n = 32
    bm = bmesh.new()
    dato, orilla = bm.faces.layers.int.new(DATO), bm.verts.layers.float.new('orilla')
    filas = [[bm.verts.new((r * math.cos(2 * math.pi * i / n), y, r * math.sin(2 * math.pi * i / n))) for i in range(n)] for r, y in perfil]
    for k, (a, b) in enumerate(zip(filas, filas[1:])):
        for i in range(n):
            f = bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
            f[dato] = N['llanta'] if k < 8 else N['negro'] if (k == 10 and i % 4 < 2) else N['rin']
    f = bm.faces.new(filas[-1])
    f[dato] = N['rin']
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ventanas = [f for f in bm.faces if f[dato] == N['negro']]
    bmesh.ops.inset_region(bm, faces=ventanas, thickness=0.006, depth=-0.02)
    if s < 0:
        bmesh.ops.scale(bm, vec=(1, -1, 1), verts=bm.verts)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bmesh.ops.translate(bm, vec=(x, s * 0.735, RADIO), verts=bm.verts)
    bm.normal_update()
    return bm


def detalles():
    partes = [rueda(x, s) for x in RUEDAS for s in (1, -1)]
    giro = lambda eje, g: Matrix.Rotation(math.radians(g), 3, eje)
    for s in (1, -1):
        partes.append(caja((0.075, 0.15, 0.105), (0.70, s * 0.865, 1.005), 'negro', 0.026, giro('Z', s * -12)))
        partes.append(caja((0.05, 0.10, 0.035), (0.72, s * 0.775, 0.975), 'negro', 0.01))
        for x in (0.06, -0.80):
            partes.append(caja((0.17, 0.03, 0.036), (x, s * 0.806, 0.80), 'negro', 0.012))
        partes.append(caja((0.012, 0.46, 0.016), (0.905 - 0.03 * s, s * 0.30 - 0.08, 0.998 + 0.012 * s), 'negro', 0.004, giro('Y', 45) @ giro('X', 5)))
    partes.append(caja((0.022, 0.46, 0.225), (2.036, 0, 0.405), 'placa', 0.008, giro('Y', -6)))
    partes.append(caja((0.022, 0.46, 0.225), (-2.02, 0, 0.665), 'placa', 0.008, giro('Y', 5)))
    partes.append(caja((0.09, 0.055, 0.055), (-1.99, -0.46, 0.262), 'negro', 0.02))
    antena = bmesh.new()
    bmesh.ops.create_cone(antena, cap_ends=True, segments=6, radius1=0.006, radius2=0.004, depth=0.62)
    bmesh.ops.transform(antena, matrix=Matrix.Translation((1.02, 0.735, 1.18)) @ giro('Y', -28).to_4x4(), verts=antena.verts)
    partes.append(marcar(antena, 'negro'))
    return partes


# --- Sombra propia y archivo ------------------------------------------------------------------------------------------
def unir(partes):
    todo = bmesh.new()
    todo.faces.layers.int.new(DATO)
    todo.verts.layers.float.new('orilla')
    for bm in partes:
        me = bpy.data.meshes.new('x')
        bm.to_mesh(me)
        todo.from_mesh(me)
    bmesh.ops.triangulate(todo, faces=todo.faces)
    bmesh.ops.dissolve_degenerate(todo, edges=todo.edges, dist=0.0004)
    bmesh.ops.triangulate(todo, faces=todo.faces)
    return todo


def rayos(n=72):
    dorado = math.pi * (3 - math.sqrt(5))
    return [Vector((math.sqrt(1 - z * z) * math.cos(dorado * i), math.sqrt(1 - z * z) * math.sin(dorado * i), z)) for i, z in ((i, 1 - (i + 0.5) / n) for i in range(n))]


def oclusion(arbol, p, n):
    base = n.to_track_quat('Z', 'Y').to_matrix()
    libre = peso = 0.0
    for r in RAYOS:
        d = base @ r
        w = r.z
        peso += w
        toca = arbol.ray_cast(p + n * 0.006, d, 1.6)
        if toca[0] is not None:
            libre += w * min(1.0, toca[3] / 1.6) ** 0.7
        elif d.z < -0.02 and -(p.z) / d.z < 1.6:
            libre += w * min(1.0, (-p.z / d.z) / 1.6) ** 0.7
        else:
            libre += w
    return libre / peso


def guardar(bm):
    dato, orilla = bm.faces.layers.int[DATO], bm.verts.layers.float['orilla']
    bm.normal_update()
    arbol = BVHTree.FromBMesh(bm)
    vertices, indice, tri, ao = [], {}, [], {}
    for f in bm.faces:
        c = f.calc_center_median()
        if f.calc_area() < 1e-8 or (f.normal.z < -0.9 and c.z < 0.27) or (abs(c.y) < 0.68 and f.normal.y * c.y < 0 and abs(f.normal.y) > 0.8 and c.z < 0.65):
            continue  # la panza y la espalda de las llantas nunca se ven
        for l in f.loops:
            v = l.vert
            n = Vector((0, 0, 0))
            for g in v.link_faces:
                if g[dato] == f[dato] and g.normal.dot(f.normal) > 0.80:
                    n += g.normal * g.calc_area()
            n = n.normalized() if n.length > 1e-9 else f.normal
            llave_ao = (v.index, round(n.x, 1), round(n.y, 1), round(n.z, 1))
            if llave_ao not in ao:
                ao[llave_ao] = oclusion(arbol, v.co, n)
            fila = (*(round(c * 8000) for c in v.co), f[dato], round(v[orilla] * 255), *(max(-127, min(127, round(c * 127))) for c in n), round(ao[llave_ao] * 31) * 8)
            tri.append(indice.setdefault(fila, len(indice)))
    vertices = list(indice)
    assert len(vertices) < 65536, len(vertices)
    # Por columnas y guardando sólo la diferencia con el anterior: así se comprime a menos de la mitad.
    crudo = b''.join(struct.pack('<hhhBBbbbB', *v) for v in vertices)
    columnas = [crudo[i::12] for i in range(12)]
    indices = struct.pack(f'<{len(tri)}H', *[(b - a) & 0xffff for a, b in zip([0, *tri], tri)])
    columnas += [indices[0::2], indices[1::2]]
    cuerpo = struct.pack('<II', len(vertices), len(tri)) + b''.join(bytes((b - a) & 255 for a, b in zip(bytes(1) + c, c)) for c in columnas[:12]) + b''.join(columnas[12:])
    destino = AQUI.parent / 'src' / 'carro' / 'carro.bin'
    destino.write_bytes(gzip.compress(cuerpo, 9, mtime=0))
    print('vértices', len(vertices), 'triángulos', len(tri) // 3, 'KB', round(destino.stat().st_size / 1024))


bpy.ops.wm.read_factory_settings(use_empty=True)
RAYOS = rayos()
baja, alta = parte_baja(), cabina()
clasificar_baja(baja)
clasificar_cabina(alta)
for b in (baja, alta):
    juntas(b)
todo = unir([baja, alta, *detalles()])
todo.verts.index_update()
guardar(todo)

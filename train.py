"""Estrae il profilo STRAPPO dai video in dataset/ e salva profile.json.
Feature per frame: distanza mano-zona, pinza pollice-indice,
posizione mano rispetto al viso, arricciamento dita. Tutto locale."""
import cv2, json, math, os, statistics
import mediapipe as mp

ZONES = [70,63,105,66,107,336,296,334,293,300,  # sopracciglia
         127,162,21,54,103,67,109, 356,389,251,284,332,297,338,  # tempie
         234,93,132,58,172,136,150,149,176,148,152,377,400,378,379,365,397,288,361,323,454]  # barba/mandibola

def dist(a,b): return math.hypot(a[0]-b[0], a[1]-b[1])

def features(face, hands):
    lm = face.landmark
    face_w = dist((lm[234].x,lm[234].y),(lm[454].x,lm[454].y)) or 1e-6
    nose = (lm[1].x, lm[1].y)
    zones = [(lm[i].x,lm[i].y) for i in ZONES]
    best = None
    for hand in hands:
        h = hand.landmark
        thumb=(h[4].x,h[4].y); index=(h[8].x,h[8].y); wrist=(h[0].x,h[0].y)
        pinch = dist(thumb,index)/face_w
        d = min(dist(index,z) for z in zones)/face_w
        curl = dist(index,wrist)/face_w
        rel_x = (index[0]-nose[0])/face_w
        rel_y = (index[1]-nose[1])/face_w
        feat = [d, pinch, curl, abs(rel_x), rel_y]
        if best is None or d < best[0]:
            best = feat
    return best

def main():
    face_mesh = mp.solutions.face_mesh.FaceMesh(max_num_faces=1)
    hands_det = mp.solutions.hands.Hands(max_num_hands=2)
    rows = []
    for name in sorted(os.listdir("dataset")):
        if not name.lower().endswith((".mov",".mp4",".m4v")): continue
        cap = cv2.VideoCapture(os.path.join("dataset",name))
        n=0
        while True:
            ok, frame = cap.read()
            if not ok: break
            n+=1
            if n % 3: continue
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            fr = face_mesh.process(rgb); hr = hands_det.process(rgb)
            if fr.multi_face_landmarks and hr.multi_hand_landmarks:
                f = features(fr.multi_face_landmarks[0], hr.multi_hand_landmarks)
                if f and f[0] < 0.35:  # solo frame con mano in zona
                    rows.append(f)
        cap.release()
        print(name, "frame utili finora:", len(rows))
    if len(rows) < 50:
        raise SystemExit("Troppo pochi frame utili: servono piu clip di strappo")
    mean = [statistics.mean(c) for c in zip(*rows)]
    std = [statistics.pstdev(c) or 0.05 for c in zip(*rows)]
    # soglia: distanza normalizzata media dei frame di strappo + margine
    dists = sorted(math.sqrt(sum(((r[i]-mean[i])/std[i])**2 for i in range(len(mean)))) for r in rows)
    threshold = dists[int(len(dists)*0.90)]
    json.dump({"mean":mean,"std":std,"threshold":threshold,"frames":len(rows)},
              open("profile.json","w"), indent=2)
    print("Profilo salvato: frame", len(rows), "soglia", round(threshold,2))

if __name__ == "__main__":
    main()

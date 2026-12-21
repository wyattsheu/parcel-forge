import sys, os, math, numpy as np
sys.argv=['x']; src=open('unwrap/sweep_faceon.py').read(); exec(src[:src.index("# real mug occupancy")])
Z=np.load('unwrap/crease/runs/d0_A_scene.npz',allow_pickle=True); cubes=Z['cubes']
z=np.load('unwrap/crease/runs/ho10_5025_r3_handover.npz'); TL=z['TL']; L=np.load('unwrap/crease/runs/ho10_5025_r3_liftstate_p0.npz'); Pw=L['P_before']; G=int(L['G'])
B=np.vstack([LF+np.array([0,0.00692-0.040,0]),RF-np.array([0,0.00692-0.040,0]),HL7]); NF=len(LF)+len(RF)
def hits(W):
    out=[]
    for k,M in enumerate(cubes):
        Lc=(np.linalg.inv(M)@np.c_[W,np.ones(len(W))].T).T[:,:3]; h=np.all(np.abs(Lc)<=0.5,axis=1)
        if h.any(): out.append((k,'finger' if h[:NF].any() else 'hand',int(h.sum())))
    return out
pin=TL[:3,3]+TL[:3,2]*TIP; rows=np.concatenate([np.arange(j*G,(j+1)*G) for j in range(54,58)]); near=rows[np.abs(Pw[rows,1]-pin[1])<0.03]; f=Pw[near].mean(0)
piv=np.array([f[0],pin[1],f[2]]); r0=pin-piv; R0=math.hypot(r0[0],r0[2])*0.92; th0=math.atan2(r0[2],r0[0])
print('pin',pin.round(3),'pivot',piv.round(3),'R0 mm',round(R0*1000,1),'start deg',round(math.degrees(th0),1))
for deg in range(int(math.degrees(th0))+5,181,10):
    th=math.radians(deg); tgt=piv+np.array([R0*math.cos(th),0,R0*math.sin(th)]); W=(TL[:3,:3]@B.T).T+tgt-TL[:3,2]*TIP
    print(deg,'tip',tgt.round(3),'hits',hits(W))
print('--- over-lip route from 95 deg')
th=math.radians(95); tgt=piv+np.array([R0*math.cos(th),0,R0*math.sin(th)])
lid=cubes[8]; lid_top=max(((lid@np.array([sx,sy,0.5,1.0]))[2]) for sx in (-0.5,0.5) for sy in (-0.5,0.5))
for name,dp in (('up40',np.array([0,0,0.04])),('up40_out60',np.array([-0.06,0,0.04]))):
    t2=tgt+dp; W=(TL[:3,:3]@B.T).T+t2-TL[:3,2]*TIP; print(name,'tip',t2.round(3),'hits',hits(W))
t3=tgt+np.array([-0.06,0,0]); t3[2]=lid_top+0.015; W=(TL[:3,:3]@B.T).T+t3-TL[:3,2]*TIP; print('lay_on_lid tip',t3.round(3),'lid top',round(lid_top,3),'hits',hits(W))

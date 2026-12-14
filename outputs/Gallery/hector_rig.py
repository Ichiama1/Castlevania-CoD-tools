"""CDMF / Hector 1.15.0 US • inverse kinematics for the Xbox row-vector convention."""
import struct
import numpy as np
from scipy.spatial.transform import Rotation
RIG=bytes.fromhex('ff0001010203030303040404040404040508090b0e101112141516171800000404')
# target, mode, start, end, bend guide
CHAINS=((29,1,5,21,6),(30,1,8,22,7),(31,1,18,27,12),(32,1,20,28,13))
NAMES=('Raiz do modelo','Raiz corporal','Base do tronco','Pelve','Tórax','Coxa D','Guia do joelho D','Guia do joelho E','Coxa E','Clavícula D','Auxiliar D','Pescoço','Guia do cotovelo D','Guia do cotovelo E','Clavícula E','Auxiliar E','Canela D','Canela E','Braço D','Cabeça','Braço E','Pé D','Pé E','Antebraço D','Antebraço E','Ponta do pé D','Ponta do pé E','Mão D','Mão E','Alvo do pé D','Alvo do pé E','Alvo da mão D','Alvo da mão E')
# Fallback frames for a collinear input pose where there is no bend plane.
BASES={
 5:[[-.03008,-.999547,0],[.122863,-.003697,-.992417],[.991968,-.029852,.122918]],
 8:[[.030073,.999548,0],[-.122848,.003696,-.992419],[-.99197,.029845,.122903]],
 18:[[0,-1,0],[-.014384,0,.999897],[-.999897,0,-.014384]],
 20:[[0,-1,0],[.141266,0,.989972],[-.989972,0,.141266]]}
BASES={k:Rotation.from_matrix(v).as_matrix() for k,v in BASES.items()}
LOWER=np.array([[0.,-1,0],[-1,0,0],[0,0,-1]])
def records(payload):
    r,t=struct.unpack_from('<II',payload,16)
    n,count,off,start=struct.unpack_from('<HHII',payload,r+4)
    if n!=33 or payload[r+off+1:r+off+66:2]!=RIG or count>4 or r+start+count*5>t:return ()
    rows=tuple(struct.iter_unpack('5B',payload[r+start:r+start+count*5]))
    return rows if all(row in CHAINS for row in rows) else ()

def solve(world,local,chains):
    """Adjust world matrices in place. Only recognized active chains participate."""
    for target,_,start,end,pole in chains:
        mid=RIG[end]
        a=world[start,3,:3].copy()
        axis=world[target,3,:3]-a
        guide=world[pole,3,:3]-a
        normal=np.cross(axis,guide)
        distance=np.linalg.norm(axis)
        norm=np.linalg.norm(normal)
        if norm<1e-6 or distance<1e-6:continue
        normal/=norm
        axis/=distance
        side=np.cross(normal,axis)
        l1=np.linalg.norm(local[mid,3,:3])
        l2=np.linalg.norm(local[end,3,:3])
        if min(l1,l2)<1e-6:continue
        d=np.clip(distance,abs(l1-l2)+1e-6,l1+l2-1e-6)
        proj=(l1*l1-l2*l2+d*d)/(2*d)
        elbow=a+axis*proj+side*np.sqrt(max(0,l1*l1-proj*proj))
        tip=a+axis*d
        # The port carries each segment's twist from the current FK plane into
        # the solved plane. A fixed rest-frame basis breaks authored knee rolls.
        upper=world[mid,3,:3]-a
        lower=world[end,3,:3]-world[mid,3,:3]
        old_normal=np.cross(lower,upper)
        old_norm=np.linalg.norm(old_normal)
        if old_norm>l1*l2*1e-6:old_normal/=old_norm
        for i,old_y,y,basis in ((start,upper/l1,(elbow-a)/l1,BASES[start]),
                                (mid,lower/l2,(tip-elbow)/l2,LOWER)):
            if old_norm>l1*l2*1e-6:
                old_axes=np.stack([np.cross(old_y,old_normal),old_y,old_normal])
                basis=world[i,:3,:3]@old_axes.T
            world[i,:3,:3]=basis@np.stack([np.cross(y,normal),y,normal])
        world[mid,3,:3]=elbow
        world[end]=local[end]@world[mid]
        world[end,3,:3]=tip
        if end in (21,22):world[end+4]=local[end+4]@world[end]
    return world

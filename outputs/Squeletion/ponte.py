"""Blender background process. Extract one armature and clip as world transforms."""
import sys,json,math
from pathlib import Path
import bpy

def sample(path,rig_index,action_index):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.fps=60
    ext=path.suffix.lower()
    if ext=='.fbx':
        bpy.ops.import_scene.fbx(filepath=str(path),use_image_search=False,use_custom_props=False,anim_offset=0)
    elif ext=='.bvh':
        bpy.ops.import_anim.bvh(filepath=str(path),frame_start=1,update_scene_fps=True,update_scene_duration=True)
    elif ext in ('.glb','.gltf'):
        bpy.ops.import_scene.gltf(filepath=str(path),import_scene_extras=False)
    else:raise ValueError('Formato desconhecido.')
    rigs=[o for o in scene.objects if o.type=='ARMATURE']
    if not rigs:raise ValueError('Sem armadura. Para nós CDMF_00…32, use Importar GLB / glTF na Gallery.')
    arm=rigs[rig_index]
    bones=list(arm.data.bones)
    if not 1<=len(bones)<=512:raise ValueError('Use uma armadura entre 1 e 512 ossos.')
    anim=arm.animation_data
    actions=[]
    def add(action,slot):
        if action and (action,slot) not in actions:actions.append((action,slot))
    if anim:
        add(anim.action,anim.action_slot)
        for track in anim.nla_tracks:
            for strip in track.strips:add(strip.action,strip.action_slot)
    if len(rigs)==1:
        for a in bpy.data.actions:
            for slot in a.slots:
                if slot.target_id_type=='OBJECT' and any(fc.data_path.startswith('pose.bones[') for layer in a.layers for strip in layer.strips
                     for bag in strip.channelbags if bag.slot_handle==slot.handle for fc in bag.fcurves):add(a,slot)
    if not actions:raise ValueError('A armadura não contém animações de ossos.')
    act,slot=actions[action_index]
    anim=arm.animation_data_create()
    anim.use_nla=False
    anim.action=act
    if slot:anim.action_slot=slot
    first,last=act.frame_range
    fps=scene.render.fps/scene.render.fps_base
    length=round((last-first)*60/fps)
    if not 5<=length<=600:raise ValueError(f'Duração de {length} quadros. Recorte para 5 a 600 quadros a 60 Hz.')
    def setframe(f):
        k=math.floor(f)
        scene.frame_set(k,subframe=f-k)
    def transform(m):
        t,q,s=m.decompose()
        if min(s)<=0 or max(s)/min(s)>1.002:raise ValueError('Aplique a escala não uniforme ou negativa antes de exportar.')
        return [*t,q.x,q.y,q.z,q.w]
    setframe(first)
    bind=[transform(arm.matrix_world@b.matrix_local) for b in bones]
    pb=[arm.pose.bones[b.name] for b in bones]
    frames=[]
    for i in range(length+1):
        setframe(first+(last-first)*i/length)
        world=arm.matrix_world
        frames.append([transform(world@b.matrix) for b in pb])
    return dict(blender=bpy.app.version_string,rigs=[o.name for o in rigs],rig=rig_index,
                clips=[a.name for a,s in actions],clip=action_index,fps=fps,frames=frames,bind=bind,
                names=[b.name for b in bones],parents=[bones.index(b.parent) if b.parent else -1 for b in bones])

if __name__=='__main__':
    src,dest,rig,clip=sys.argv[sys.argv.index('--')+1:]
    out=Path(dest)
    try:
        result=sample(Path(src),int(rig),int(clip))
        print('SGNB',result['rigs'],result['clips'],len(result['names']),len(result['frames']))
        out.write_text(json.dumps(result,allow_nan=False,separators=(',',':')),'utf8')
    except Exception as e:
        out.write_text(json.dumps({'erro':str(e)}),'utf8')
        raise

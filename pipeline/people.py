"""Poses the Microsoft Rocketbox avatars used in the walkthrough.  python people.py <Microsoft-Rocketbox/Assets> <out folder> [numbers]"""
import bpy,sys,os,glob,mathutils
# avatar, group, animation, point in the animation
P=[('Business_Female_01','Professions','f_gestic_talk_relaxed_01',.4),('Business_Male_02','Professions','m_gestic_talk_neutral_02',.4),('Business_Male_06','Professions','m_cell_phone_talk_01',.5),
('Female_Adult_08','Adults','f_cell_phone_textmessage',.5),('Male_Adult_09','Adults','m_idle_neutral_03',.3),('Female_Adult_01','Adults','f_idle_look_around_01',.4),('Male_Adult_08','Adults','m_drink_idle',.3),('Female_Adult_09','Adults','f_idle_waiting_01',.5),
('Business_Female_03','Professions','f_sit_table_idle_neutral_01',.4),('Male_Adult_16','Adults','m_sit_table_idle_neutral_02',.4),('Female_Adult_17','Adults','f_sit_chair_idle_relaxed_01',.4),('Male_Adult_04','Adults','m_sit_chair_idle_neutral_01',.4)]
P+=[('Female_Adult_04','Adults','f_walk_neutral_01',.45),('Male_Adult_12','Adults','m_walk_neutral_01',.3),('Male_Adult_18','Adults','m_walk_neutral_03',.55),('Female_Adult_12','Adults','f_walk_neutral_03',.2)]
R,OUT=sys.argv[1].rstrip('/')+'/',sys.argv[2]; sel=[int(a) for a in sys.argv[3:]] or range(len(P))
from PIL import Image
for i in sel:
    n,g,a,fr=P[i]; bpy.ops.wm.read_factory_settings(use_empty=True)
    d=f'{R}Avatars/{g}/{n}'
    bpy.ops.wm.fbx_import(filepath=f'{d}/Export/{n}.fbx'); av=list(bpy.data.objects)
    arm=[o for o in av if o.type=='ARMATURE'][0]; ms=[o for o in av if o.type=='MESH']
    if len(sel)<3 or i==0: print(n,arm.name,arm.scale,[ (o.name,len(o.data.polygons),[m.name for m in o.data.materials]) for o in ms])
    bpy.ops.wm.fbx_import(filepath=f'{R}Animations/all_animations_max_motextr_{"xy" if "walk" in a else "static"}/{a}.max.fbx')
    a2=[o for o in bpy.data.objects if o.type=='ARMATURE' and o not in av][0]
    act=a2.animation_data.action; r=act.frame_range; f=int(r[0]+(r[1]-r[0])*fr); bpy.context.scene.frame_set(f); bpy.context.view_layer.update()
    miss=[b.name for b in arm.pose.bones if b.name not in a2.pose.bones]
    # copy rotations bone by bone in armature space; keep the avatar's own bone lengths
    def walk(b):
        if b.name in a2.pose.bones:
            s=a2.pose.bones[b.name]; M=s.matrix.copy()
            if b.parent and b.parent.name in a2.pose.bones: M.translation=b.matrix.translation
            else: M.translation=s.matrix.translation
            b.matrix=M; bpy.context.view_layer.update()
        for c in b.children: walk(c)
    if arm.animation_data: arm.animation_data_clear()
    for b in arm.pose.bones:
        if not b.parent: walk(b)
    if len(sel)<3: print('missing',miss[:8],'frame',f,r)
    dg=bpy.context.evaluated_depsgraph_get(); out=[]
    for o in ms:
        me=bpy.data.meshes.new_from_object(o.evaluated_get(dg)); me.transform(o.matrix_world); q=bpy.data.objects.new(o.name+'_s',me); bpy.context.scene.collection.objects.link(q); out.append(q)
    big=max(out,key=lambda o:len(o.data.polygons)); out=[o for o in out if 'hipoly' in o.name.lower()] or [big]
    for o in list(bpy.data.objects):
        if o not in out: bpy.data.objects.remove(o)
    bpy.context.view_layer.objects.active=out[0]
    for o in out:o.select_set(True)
    if len(out)>1:bpy.ops.object.join()
    o=out[0]; 
    vs=[v.co for v in o.data.vertices]; z0=min(v.z for v in vs); feet=[v for v in vs if v.z<z0+.12]; cx=sum(v.x for v in feet)/len(feet); cy=sum(v.y for v in feet)/len(feet)
    if '_sit_' in a: # origin at the seat, below the hips
        hip=[v for v in vs if z0+.42<v.z<z0+.6]; cx=sum(v.x for v in hip)/len(hip); cy=sum(v.y for v in hip)/len(hip)
    o.data.transform(mathutils.Matrix.Translation((-cx,-cy,-z0)))
    h=max(v.co.z for v in o.data.vertices); print(n,a,'height',round(h,3),'tris',sum(len(p.vertices)-2 for p in o.data.polygons),[m.name for m in o.data.materials])
    T=glob.glob(d+'/Textures/*.tga'); tmp=f'{OUT}/tex/{i}'; os.makedirs(tmp,exist_ok=True)
    for m in o.data.materials:
        k='head' if 'head' in m.name.lower() else 'opacity' if 'opac' in m.name.lower() else 'body'
        c=[t for t in T if t.endswith(k+'_color.tga')][0]; im=Image.open(c)
        m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); b=nt.nodes.new('ShaderNodeBsdfPrincipled'); u=nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(b.outputs[0],u.inputs[0])
        b.inputs['Roughness'].default_value=.62 if k!='body' else .8; b.inputs['Metallic'].default_value=0
        p=f'{tmp}/{k}.'+('png' if k=='opacity' else 'jpg')
        if k=='opacity': im.convert('RGBA').resize((512,512),Image.LANCZOS).save(p)
        else: im.convert('RGB').save(p,quality=93)
        t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(p); nt.links.new(t.outputs[0],b.inputs['Base Color'])
        if k=='opacity': nt.links.new(t.outputs[1],b.inputs['Alpha'])
        if k!='opacity':
            nm=Image.open(c.replace('_color','_normal')).convert('RGB').resize((1024,1024),Image.LANCZOS); nm.save(f'{tmp}/{k}_n.png'); sp=Image.open(c.replace('_color','_specular')).convert('L').resize((512,512),Image.LANCZOS)
            ro=sp.point(lambda v:int(max(95,(225 if k=='body' else 190)-v*.62))); z=Image.new('L',ro.size,0); Image.merge('RGB',(Image.new('L',ro.size,255),ro,z)).save(f'{tmp}/{k}_r.png')
            q=nt.nodes.new('ShaderNodeTexImage'); q.image=bpy.data.images.load(f'{tmp}/{k}_n.png'); q.image.colorspace_settings.name='Non-Color'; nn=nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(q.outputs[0],nn.inputs['Color']); nt.links.new(nn.outputs[0],b.inputs['Normal'])
            q=nt.nodes.new('ShaderNodeTexImage'); q.image=bpy.data.images.load(f'{tmp}/{k}_r.png'); q.image.colorspace_settings.name='Non-Color'; se=nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(q.outputs[0],se.inputs[0]); nt.links.new(se.outputs['Green'],b.inputs['Roughness']); nt.links.new(se.outputs['Blue'],b.inputs['Metallic'])
        m.name=k
    bpy.ops.export_scene.gltf(filepath=f'{OUT}/p{i}.glb',use_selection=False,export_apply=True,export_animations=False,export_image_format='AUTO')

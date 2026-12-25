// node optimize.mjs <in.glb> <out.glb> [texture size] : weld, quantize, meshopt and WebP
import {NodeIO} from '@gltf-transform/core';import {ALL_EXTENSIONS,EXTMeshoptCompression} from '@gltf-transform/extensions';
import {MeshoptDecoder,MeshoptEncoder} from 'meshoptimizer';import * as F from '@gltf-transform/functions';import sharp from 'sharp';
await MeshoptDecoder.ready;await MeshoptEncoder.ready;
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({'meshopt.decoder':MeshoptDecoder,'meshopt.encoder':MeshoptEncoder});
const a=process.argv.slice(2),size=+(a.at(-1))||0,L=size?a.slice(0,-1):a;
for(let i=0;i<L.length;i+=2){const d=await io.read(L[i]),level=/raw_/.test(L[i]),T=[];
  if(!level)T.push(F.dedup(),F.flatten(),F.join({keepNamed:false}));T.push(F.weld());
  if(size)T.push(F.textureCompress({encoder:sharp,targetFormat:'webp',resize:[size,size],quality:82}));
  T.push(F.prune({keepAttributes:true,keepLeaves:true}));
  // building levels keep exact positions so neighbouring walls meet without hairline gaps
  if(level)T.push(F.reorder({encoder:MeshoptEncoder,target:'size'}),F.quantize({pattern:/^(NORMAL|TEXCOORD|COLOR)(_\d+)?$/,quantizeTexcoord:16,quantizeColor:8,quantizeNormal:8}),d=>d.createExtension(EXTMeshoptCompression).setRequired(true).setEncoderOptions({method:EXTMeshoptCompression.EncoderMethod.QUANTIZE}));
  else T.push(F.meshopt({encoder:MeshoptEncoder,level:'medium',quantizePosition:14,quantizeTexcoord:12,quantizeColor:8,quantizeNormal:8,quantizationVolume:'mesh'}));
  await d.transform(...T);await io.write(L[i+1],d)}

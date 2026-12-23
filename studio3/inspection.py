"""Static torque overlay and screen-space shading for Studio 3.3."""

from functools import lru_cache

import numpy as np

from host.config.tools import JENGA
from host.ik import forward_kinematics_from_servos
from host.simulation.loads import budget, shoulder_load


@lru_cache(maxsize=8)
def model(tool=JENGA):
    return budget(tool=tool)


def torques(q, cfg):
    _, moments = model(cfg.tool)
    pose = forward_kinematics_from_servos(q, cfg.kinematics)
    angles = [pose.theta1_deg, pose.theta1_deg + pose.theta2_deg, pose.gripper_pitch_deg]
    _, b, c = moments
    shoulder = shoulder_load(moments, angles, cfg.springs)[1]
    wrist = c * np.cos(np.radians(angles[2]))
    elbow = (b - c) * np.cos(np.radians(angles[1])) + wrist
    return np.abs([shoulder, elbow, wrist])


def thermal(name, loads, tool=JENGA):
    row = model(tool)[0].get(name)
    if row is None:
        return None
    t = np.clip(loads[row[2]] / 10, 0, 2)
    green = np.array([0.24, 0.89, 0.67])
    yellow = np.array([1.0, 0.84, 0.32])
    red = np.array([1.0, 0.28, 0.24])
    return (*(green + (yellow - green) * min(t, 1) + (red - yellow) * max(t - 1, 0)), 0.28)


SCREEN = """#version 330
void main(){
 vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
 gl_Position=vec4(2.*p-1.,0.,1.);
}
"""
POST = """#version 330
uniform sampler2D imageTex, zTex, behind;
uniform bool ao, ortho;
uniform int ghost;
out vec4 color;
float linearZ(ivec2 p){
 float z=texelFetch(zTex,p,0).r;
 return ortho ? 10000.*(z-.5) : 2./(1.-z*.9998);
}
void main(){
 ivec2 p=ivec2(gl_FragCoord.xy), size=textureSize(zTex,0);
 color=texelFetch(imageTex,p,0);
 int id=int(round(color.a*255.));
 if(ghost>0 && id==ghost){
   color.rgb=mix(texelFetch(behind,p,0).rgb,color.rgb,.32);
 }else if(ao && id>0){
   float z=linearZ(p),occ=0.;
   // Opposing taps cancel the first-order gradient on flat inclined surfaces.
   for(int i=0;i<8;i++){
     float a=float(i)*2.39996;
     ivec2 d=ivec2(round(vec2(cos(a),sin(a))*(2.+float(i)*1.6)));
     float l=z-linearZ(clamp(p-d,ivec2(0),size-1));
     float r=z-linearZ(clamp(p+d,ivec2(0),size-1));
     float bend=smoothstep(.35,4.,l+r);
     occ+=bend*(1.-smoothstep(8.,45.,max(abs(l),abs(r))));
   }
   color.rgb*=1.-.065*occ;
 }
}
"""

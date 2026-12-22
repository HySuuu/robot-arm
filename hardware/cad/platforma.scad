// R2 • mm • oś obrotu (0,0), przód +X. Do eksportu płyty wybierz bare.
bare = true;
r = 365;
back = 80;
holes = [[45,55],[45,-55],[-45,-55],[-20,55]];
module plate(){
    difference(){
        translate([-back,-r,-7]) cube([back+r,2*r,7]);
        // 4x M4x0.7-6H THRU. Pilot representation only.
        for(p=holes) translate([p.x,p.y,-8]) cylinder(d=3.3,h=9,$fn=48);
    }
}
color("silver") plate();
if (!bare) {
    for(m=[[-back+20,r-20,"#ffeb00"],[r-20,r-20,"#e600c8"],
           [r-20,20-r,"#00ebeb"],[20-back,20-r,"#ff8200"]])
        color(m[2]) translate([m.x-12,m.y-12,0]) cube([24,24,0.08]);
    %translate([-70,-70,0]) cube([140,140,52]);
}

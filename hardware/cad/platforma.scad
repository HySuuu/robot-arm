// RA-P02 • R2 • mm • oś obrotu (0,0) w środku płyty, przód +X, blat Z = 0. Do eksportu płyty wybierz bare.
bare = true;
side = 340;
thick = 7;
holes = [[45,55],[45,-55],[-45,-55],[-20,55]];
module plate(){
    difference(){
        translate([-side/2,-side/2,0]) cube([side,side,thick]);
        // 4x M4x0.7-6H THRU. Pilot representation only.
        for(p=holes) translate([p.x,p.y,-1]) cylinder(d=3.3,h=thick+2,$fn=48);
    }
}
color("silver") plate();
if (!bare) {
    for(m=[[-60,345,"#ffeb00"],[345,345,"#e600c8"],[345,-345,"#00ebeb"],[-60,-345,"#ff8200"]])
        color(m[2]) translate([m.x-12,m.y-12,0]) cube([24,24,0.08]);
    %translate([-70,-70,thick]) cube([140,140,52]);
}

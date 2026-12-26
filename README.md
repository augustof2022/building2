# Building 2 walkthrough

A web page for prospective tenants of Building 2. Walk in from the street, pick a unit, see its floor area, remove the wall to the next unit, furnish it and put people inside to judge the size. The Light button changes the time of day, the sun and sky, and switches or dims the room, hallway, courtyard and basement lights separately. It also has the High quality setting and a lighter one for slower phones.

The page is static. `index.html`, `style.css`, `app.js` and `assets/` are everything it needs, so GitHub Pages can serve this folder as it is (Settings, Pages, Deploy from a branch, `/ (root)`).

## What comes from the plans and what is assumed

Walls, columns, doors, windows, stairs, ramps, parking bays and unit numbers follow the floor plans. Areas are computed from the plan dimensions, inside wall face to inside wall face, with the toilet included and columns not deducted. Treat them as approximate.

Not on the plans, so assumed: 3.0 m ceilings, floor levels above the ground floor and for Basement 2, slab thickness, how the ramp falls between the street and Basement 2, all finishes, lights and furniture. The brick, timber soffits and screens follow the look of the rendered image. The neighbouring buildings and the view of the town and hills behind are modelled to resemble the surroundings. They are not a survey. The time-of-day presets assume that the front faces about west.

## Changing things

The page itself:

    npm install
    npm run build     # writes app.js
    npm run serve

The building model, only when the plan changes. It needs Python with `bpy`, `numpy`, `scipy`, `shapely`, `mapbox-earcut`, `pillow` and `oidn`:

    cd pipeline
    python scene.py scene.pkl                 # geometry in geo.py, materials in mats.py
    sh bakeall.sh "$PWD/scene.pkl" "$PWD/bake" 48 32   # light, about three hours on 4 cores. Sky, room, hallway, courtyard and basement lights and sun bounce are baked apart, the page mixes them. Finished passes are skipped, so it can be stopped and started
    python export.py scene.pkl bake out       # light maps, plan.json, raw models
    node optimize.mjs out/raw_G.glb ../assets/model/G.glb   # and so on for each level
    cp out/lm_*.webp out/plan.json ../assets/model/

| File | What it does |
| --- | --- |
| `src/engine.js` | Loads the model, mixes the baked light, live sun shadows, reflections, sky |
| `src/post.js` | High quality only: contact shading, a picture that sharpens while you stand still, glow and colour |
| `src/view.js` | Sky, and the town and hills behind the building |
| `src/nav.js` | Walking, collisions, stairs and ramps |
| `src/fitout.js` | Furniture layouts and placing people |
| `src/main.js` | Page, floor views, combining units, doors |
| `pipeline/geo.py` | The building, measured from the plans |
| `pipeline/textures.py` | Surface textures and close-up grain: `python textures.py <source maps> <2K maps> ../assets/tex` |
| `pipeline/car.py`, `trees.mjs`, `people.py` | Rebuild the car, trees and people from their sources, then run `optimize.mjs` with 1024 as the last argument |
| `pipeline/gaps.py` | Looks out from 5,000 spots a visitor can reach and lists every hole in a wall or floor |

Credits for models, textures and libraries are in [CREDITS.md](CREDITS.md).

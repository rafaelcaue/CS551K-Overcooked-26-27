const tileSize = 56;
const tiles = {
    ' ': 'floor', X: 'counter', P: 'pot', O: 'onions',
    T: 'tomatoes', D: 'dishes', S: 'serve'
};
const directions = { '0,-1': 'NORTH', '0,1': 'SOUTH', '-1,0': 'WEST', '1,0': 'EAST' };
const hats = ['green', 'purple'];

async function loadAtlas(name) {
    const image = new Image();
    image.src = '/static/assets/' + name + '.png';
    const [response] = await Promise.all([fetch('/static/assets/' + name + '.json'), image.decode()]);
    if (!response.ok) throw new Error('Could not load ' + name);
    const metadata = await response.json();
    const frames = metadata.frames || Object.fromEntries(
        metadata.textures[0].frames.map(frame => [frame.filename, frame])
    );
    return {image, frames};
}

function drawSprite(ctx, atlas, name, x, y) {
    const entry = atlas.frames[name + '.png'];
    if (!entry) return false;
    const f = entry.frame;
    ctx.drawImage(atlas.image, f.x, f.y, f.w, f.h, x * tileSize, y * tileSize, tileSize, tileSize);
    return true;
}

function soupName(ingredients, status) {
    const tomatoes = ingredients.filter(item => item.name === 'tomato').length;
    return 'soup_' + status + '_tomato_' + tomatoes + '_onion_' + (ingredients.length - tomatoes);
}

export class Kitchen {
    constructor(canvas) {
        this.canvas = canvas;
        this.context = canvas.getContext('2d');
    }

    async load() {
        const names = ['terrain', 'chefs', 'objects', 'soups'];
        const atlases = await Promise.all(names.map(loadAtlas));
        this.atlases = Object.fromEntries(names.map((name, i) => [name, atlases[i]]));
    }

    setTerrain(terrain) {
        this.terrain = terrain;
        const rows = terrain.map((row, y) =>
            'Row ' + y + ': ' + Array.from(row, symbol => tiles[symbol]).join(', '));
        this.canvas.setAttribute('aria-description',
            terrain[0].length + ' columns by ' + terrain.length + ' rows, starting at the top left. ' + rows.join('. '));
        this.canvas.width = terrain[0].length * tileSize;
        this.canvas.height = terrain.length * tileSize;
        this.context.imageSmoothingEnabled = false;
        // The floor and worktops stay fixed throughout a match.
        this.background = document.createElement('canvas');
        this.background.width = this.canvas.width;
        this.background.height = this.canvas.height;
        const ctx = this.background.getContext('2d');
        ctx.imageSmoothingEnabled = false;
        for (let y = 0; y < terrain.length; y++) {
            for (let x = 0; x < terrain[y].length; x++) {
                drawSprite(ctx, this.atlases.terrain, tiles[terrain[y][x]], x, y);
            }
        }
    }

    drawObject(obj) {
        const [x, y] = obj.position;
        const ctx = this.context;
        if (obj.name !== 'soup') {
            drawSprite(ctx, this.atlases.objects, obj.name, x, y);
            return;
        }
        const inPot = this.terrain[y][x] === 'P';
        const status = inPot ? (obj.is_ready ? 'cooked' : 'idle') : 'done';
        const ingredients = obj._ingredients;
        const drawn = drawSprite(ctx, this.atlases.soups, soupName(ingredients, status), x, y);
        // The artwork covers up to three ingredients. Larger custom recipes still show their size.
        if (!drawn && ingredients.length) {
            drawSprite(ctx, this.atlases.soups, soupName(ingredients.slice(0, 3), status), x, y);
        }
        const label = obj.is_cooking ? String(obj.cook_time - obj.cooking_tick)
            : (!drawn ? String(ingredients.length) : '');
        if (label) {
            const labelX = (x + .5) * tileSize;
            const labelY = (y + .85) * tileSize;
            ctx.font = 'bold 15px sans-serif';
            ctx.textAlign = 'center';
            ctx.strokeStyle = '#15251c';
            ctx.lineWidth = 3;
            ctx.strokeText(label, labelX, labelY);
            ctx.fillStyle = 'white';
            ctx.fillText(label, labelX, labelY);
        }
    }

    draw(state) {
        this.context.clearRect(0, 0, this.canvas.width, this.canvas.height);
        this.context.drawImage(this.background, 0, 0);
        state.objects.forEach(obj => this.drawObject(obj));
        state.players.forEach((chef, index) => {
            const [x, y] = chef.position;
            const direction = directions[chef.orientation.join(',')];
            const held = chef.held_object;
            let item = held ? '-' + held.name : '';
            if (held && held.name === 'soup') {
                item = held._ingredients.some(obj => obj.name === 'onion') ? '-soup-onion' : '-soup-tomato';
            }
            drawSprite(this.context, this.atlases.chefs, direction + item, x, y);
            drawSprite(this.context, this.atlases.chefs, direction + '-' + hats[index] + 'hat', x, y);
        });
        const descriptions = state.players.map((chef, i) =>
            'chef' + i + ' at ' + chef.position.join(', ') + ', facing ' +
            directions[chef.orientation.join(',')].toLowerCase() + ', holding ' +
            (chef.held_object ? chef.held_object.name : 'nothing'));
        this.canvas.setAttribute('aria-label', descriptions.join('. '));
    }
}

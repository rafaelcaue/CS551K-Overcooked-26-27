import {Kitchen} from './kitchen.js';

const element = id => document.getElementById(id);
const kitchen = new Kitchen(element('board'));
const previews = JSON.parse(element('layout-previews').textContent);
const socket = io();
let assetsReady = false;
let assetError = false;
let lobby = null;
let matchId = null;
let starting = false;
let stopping = false;

function refreshControls() {
    const active = matchId !== null;
    const ready = socket.connected && lobby && lobby.team_connected && !lobby.busy;
    element('layout').disabled = active || starting;
    element('duration').disabled = active || starting;
    element('start').hidden = active;
    element('start').disabled = !assetsReady || !ready || starting;
    element('stop').hidden = !active;
    element('stop').disabled = stopping;
    let message;
    if (assetError) message = 'The kitchen artwork could not load. Reload the page to retry.';
    else if (!socket.connected || !lobby) message = 'Connecting to the match server…';
    else if (!lobby.team_connected) message = 'Waiting for the Jason team. Start the agent program to connect both chefs.';
    else if (!assetsReady) message = 'Loading the kitchen…';
    else if (lobby.awaiting_team) message = 'Waiting for both chefs to finish the previous match.';
    else if (lobby.busy && !active && !starting) message = 'A match is running in another window.';
    else message = 'Jason team connected.';
    element('connection').textContent = message;
}

function describeOrders(orders, empty) {
    if (!orders.length) return empty;
    const recipes = new Map();
    for (const order of orders) {
        const counts = new Map();
        for (const name of order.ingredients) counts.set(name, (counts.get(name) || 0) + 1);
        const recipe = Array.from(counts, ([name, n]) => n + ' × ' + name).join(' + ');
        recipes.set(recipe, (recipes.get(recipe) || 0) + 1);
    }
    return Array.from(recipes, ([recipe, count]) =>
        count === 1 ? recipe : recipe + ' (' + count + ' orders)'
    ).join(' / ');
}

function showSnapshot(snapshot) {
    const seconds = Math.max(0, Math.ceil(snapshot.time_left));
    element('score').textContent = snapshot.score;
    element('time').textContent = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
    element('allowed').textContent = describeOrders(snapshot.state.all_orders, 'No orders remaining');
    element('bonus').textContent = describeOrders(snapshot.state.bonus_orders, 'None');
    kitchen.draw(snapshot.state);
}

function showPreview() {
    if (!assetsReady || starting || matchId !== null) return;
    const layout = element('layout');
    const preview = previews[layout.value];
    kitchen.setTerrain(preview.terrain);
    kitchen.draw(preview.state);
    element('kitchen-title').textContent = layout.selectedOptions[0].textContent + ' preview';
    element('board').hidden = false;
    element('placeholder').hidden = true;
    element('match-stats').hidden = true;
    element('orders').hidden = true;
}

element('layout').addEventListener('change', showPreview);
kitchen.load().then(() => {
    assetsReady = true;
    showPreview();
    refreshControls();
}).catch(() => {
    assetError = true;
    element('placeholder').textContent = 'Layout preview unavailable.';
    refreshControls();
});

socket.on('connect', () => socket.emit('watch'));
socket.on('disconnect', () => {
    if (matchId !== null || starting) element('result').textContent = 'Connection to the match server lost.';
    lobby = null;
    matchId = null;
    starting = false;
    stopping = false;
    refreshControls();
});
socket.on('lobby', data => {
    lobby = data;
    refreshControls();
});
element('controls').addEventListener('submit', event => {
    event.preventDefault();
    if (element('start').disabled) return;
    const layout = element('layout').value;
    const duration = element('duration').valueAsNumber;
    starting = true;
    element('result').textContent = 'Starting match…';
    refreshControls();
    socket.emit('create', {layout, duration});
});
element('stop').addEventListener('click', () => {
    if (matchId === null || stopping) return;
    stopping = true;
    refreshControls();
    socket.emit('leave');
});
socket.on('creation_failed', data => {
    starting = false;
    element('result').textContent = data.error;
    refreshControls();
});
socket.on('start_game', data => {
    matchId = data.match_id;
    starting = false;
    stopping = false;
    kitchen.setTerrain(data.terrain);
    showSnapshot(data.snapshot);
    element('kitchen-title').textContent = element('layout').selectedOptions[0].textContent;
    element('board').hidden = false;
    element('placeholder').hidden = true;
    element('match-stats').hidden = false;
    element('orders').hidden = false;
    element('result').textContent = 'Match in progress.';
    refreshControls();
});
socket.on('state_update', data => {
    if (matchId === data.match_id) showSnapshot(data);
});
socket.on('end_game', data => {
    if (matchId !== data.match_id) return;
    showSnapshot(data.snapshot);
    const outcomes = {
        finished: 'Match finished.', stopped: 'Match stopped.',
        disconnected: 'Jason team disconnected.', error: 'The server ended the match after an error.'
    };
    element('result').textContent = (outcomes[data.status] || 'Match ended.')
        + ' Final score: ' + data.snapshot.score + ' (' + element('layout').selectedOptions[0].textContent + ').';
    matchId = null;
    stopping = false;
    refreshControls();
});

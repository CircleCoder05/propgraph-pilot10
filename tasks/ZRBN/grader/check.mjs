import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const { default: RBush } = await import(pathToFileURL(resolve(process.argv[2], 'index.js')));
const box = (id, minX, minY, maxX = minX, maxY = minY) => ({ id, minX, minY, maxX, maxY });

switch (process.argv[3]) {
case 'R1_F1': {
    const center = box('center', -1, -1, 1, 1);
    const left = box('left', -4, 0, -3, 0);
    const right = box('right', 3, 0, 4, 0);
    const corner = box('corner', 3, 3);
    const tree = new RBush(4).load([right, center, corner, left, box('far', 20, 20)]);
    assert.deepEqual(tree.nearest(0, 0, 10, 3), [
        { item: center, distance: 0 }, { item: left, distance: 3 }, { item: right, distance: 3 }
    ]);
    assert.deepEqual(tree.nearest(0, 0, 2).map(hit => hit.item.id), ['center', 'left']);
    break;
}
case 'R1_F2': {
    class PointIndex extends RBush {
        toBBox(item) { return box('', item.x, item.y); }
    }
    const tree = new PointIndex();
    const point = { x: 1, y: 2 };
    assert.deepEqual(tree.nearest(1, 2, 3), []);
    tree.insert(point);
    assert.deepEqual(tree.nearest(1, 2, 1, 0), [{ item: point, distance: 0 }]);
    assert.deepEqual(tree.nearest(1, 2, 0), []);
    for (const args of [[0, NaN, 1], [0, 0, -1], [0, 0, 1.5], [0, 0, 1, -1]]) {
        assert.throws(() => tree.nearest(...args), RangeError);
    }
    break;
}
case 'R2_F1': {
    const tree = new RBush().load([box('corner', 2, 2), box('axis', 3, 0)]);
    assert.equal(tree.nearest(0, 0, 1)[0].item.id, 'corner');
    assert.equal(tree.nearest(0, 0, 1, Infinity, { metric: 'manhattan' })[0].item.id, 'axis');
    assert.throws(() => tree.nearest(0, 0, 1, Infinity, { metric: 'unknown' }), RangeError);
    break;
}
case 'R2_X1': {
    const tree = new RBush().load([box('corner', 2, 2, 5, 5), box('axis', 3, 0, 4, 2)]);
    assert.equal(tree.nearest(0, 0, 5, 3).length, 2);
    assert.deepEqual(tree.nearest(0, 0, 5, 3, { metric: 'manhattan' }).map(h => h.distance), [3]);
    break;
}
case 'R3_F1': {
    const tree = new RBush().load([box('near', 0, 0), box('far', 5, 0)]);
    assert.deepEqual(tree.nearest(0, 0, 2, 10, { predicate: x => x.id === 'far' }).map(h => h.item.id),
        ['far']);
    assert.throws(() => tree.nearest(0, 0, 1, 10, { predicate: true }), TypeError);
    break;
}
case 'R3_X1': {
    const tree = new RBush().load([box('skip', 0, 0), box('corner', 2, 2), box('keep', 3, 0)]);
    const hits = tree.nearest(0, 0, 1, 3, {metric: 'manhattan', predicate: x => x.id !== 'skip'});
    assert.deepEqual(hits.map(h => [h.item.id, h.distance]), [['keep', 3]]);
    break;
}
case 'R4_F1': {
    const seam = box('seam', 99, 0);
    const tree = new RBush().load([seam, box('center', 4, 0)]);
    assert.deepEqual(tree.nearest(101, 0, 1, 2, { periodX: 100 }), [{ item: seam, distance: 2 }]);
    assert.throws(() => tree.nearest(1, 0, 1, 2, { periodX: 0 }), RangeError);
    break;
}
case 'R4_X1': {
    const seam = box('seam', 99, 2);
    const tree = new RBush().load([seam, seam, box('skip', 1, 0), box('center', 4, 0)]);
    const options = { periodX: 100, predicate: x => x.id !== 'skip' };
    assert.deepEqual(tree.nearest(1, 0, 2, 3, options).map(h => h.item.id), ['seam', 'center']);
    assert.deepEqual(tree.nearest(1, 0, 2, 3, {
        ...options, metric: 'manhattan'
    }).map(h => h.item.id), ['center']);
    break;
}
case 'R5_F1': {
    const item = box('box', 2, -4, 3, -3);
    const tree = new RBush().insert(item);
    assert.deepEqual(tree.nearestReport(0, 0, 1, 5, {metric: 'manhattan'}),
        [{item, distance: 5, dx: 2, dy: -3, shiftX: 0}]);
    break;
}
case 'R5_X1': {
    const item = box('edge', 96, -3, 99, -2);
    const tree = new RBush().insert(item);
    const options = {periodX: 100, metric: 'manhattan'};
    assert.deepEqual(tree.nearestReport(101, 0, 1, 5, options),
        [{item, distance: 4, dx: -2, dy: -2, shiftX: -100}]);
    const tie = box('tie', 50, 0);
    assert.deepEqual(new RBush().insert(tie).nearestReport(100, 0, 1, 50, {periodX: 100}),
        [{item: tie, distance: 50, dx: -50, dy: 0, shiftX: -100}]);
    break;
}
case 'R6_F1': {
    const tree = new RBush().load([box('here', 0, 0), box('east', 4, 0), box('west', -2, 0)]);
    assert.equal(tree.nearest(0, 0, 1, 4, {directionX: 'east'})[0].item.id, 'east');
    assert.equal(tree.nearestReport(0, 0, 1, 4, {directionX: 'west'})[0].dx, -2);
    assert.throws(() => tree.nearest(0, 0, 1, 4, {directionX: 'north'}), RangeError);
    break;
}
case 'R6_X1': {
    const item = box('edge', 99, 2);
    const tree = new RBush().insert(item);
    const options = {periodX: 100, directionX: 'east', metric: 'manhattan'};
    assert.deepEqual(tree.nearestReport(1, 0, 1, 99, options), []);
    assert.deepEqual(tree.nearestReport(1, 0, 1, 100, options),
        [{item, distance: 100, dx: 98, dy: 2, shiftX: 0}]);
    break;
}
case 'R7_F1': {
    const item = box('shared', 2, 0);
    const first = new RBush().insert(item);
    const second = new RBush().load([box('closest', 1, 0), item]);
    assert.deepEqual(RBush.mergeNearest([first, second], 0, 0, 2).map(h => [h.item.id, h.index]),
        [['closest', 1], ['shared', 0]]);
    assert.deepEqual(RBush.mergeNearest([], 0, 0, 2), []);
    assert.throws(() => RBush.mergeNearest([], 0, 0, -1), RangeError);
    break;
}
case 'R7_X1': {
    const first = new RBush().load([box('hidden', 0, 0), box('central', 2, 0)]);
    const edge = box('edge', 99, 1);
    const second = new RBush().insert(edge);
    assert.deepEqual(RBush.mergeNearest([first, second], 1, 0, 1, 5, {
        periodX: 100, directionX: 'west', metric: 'manhattan', predicate: item => item.id !== 'hidden'
    }), [{item: edge, distance: 3, dx: -2, dy: 1, shiftX: -100, index: 1}]);
    break;
}
default:
    process.exitCode = 2;
}

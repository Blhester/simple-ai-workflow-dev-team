'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { equipmentSlug } = require('./equipment-slug.cjs');

test('lowercases equipment names and collapses whitespace', () => {
  assert.equal(equipmentSlug('  Enchanted   Steel Sword  '), 'enchanted-steel-sword');
});

test('keeps digits and normalizes punctuation runs', () => {
  assert.equal(equipmentSlug('  Mk. 2 / Steel---Sword!  '), 'mk-2-steel-sword');
});

test('returns an empty slug when the name has no ASCII letters or digits', () => {
  assert.equal(equipmentSlug(' !!! / '), '');
});

test('treats a non-ASCII letter as a separator even when it lowercases to ASCII', () => {
  assert.equal(equipmentSlug('Iron\u212APlate'), 'iron-plate');
});

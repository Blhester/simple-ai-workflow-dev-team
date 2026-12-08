'use strict';

function equipmentSlug(name) {
  const groups = name.match(/[A-Za-z0-9]+/g) ?? [];
  return groups.join('-').toLowerCase();
}

module.exports = { equipmentSlug };

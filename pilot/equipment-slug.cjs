'use strict';

function equipmentSlug(name) {
  return name.trim().toLowerCase().replace(/\s+/g, '-');
}

module.exports = { equipmentSlug };

"use strict";const e=require("../../common/vendor.js");require("../libs/lodash/_baseToString.js");exports.isEmpty=s=>!s&&0!==s||e.isArray(s)&&0===s.length||e.isObject(s)&&!Object.keys(s).length;

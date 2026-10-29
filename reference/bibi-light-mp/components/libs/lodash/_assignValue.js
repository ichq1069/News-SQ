"use strict";const e=require("./_eq.js"),t=Object.prototype.hasOwnProperty;exports.assignValue=function(s,o,n){const r=s[o];t.call(s,o)&&e.eq(r,n)&&(void 0!==n||o in s)||(s[o]=n)};

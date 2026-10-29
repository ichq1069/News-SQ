"use strict";const e=require("./_common.js");exports.isIndex=function(t,n){return!!(n=null==n?e.MAX_SAFE_INTEGER:n)&&("number"==typeof t||e.reIsUint.test(t))&&t>-1&&t%1==0&&t<n};

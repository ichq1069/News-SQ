"use strict";const r=require("../rule/index.js");exports.required=(e,s,i,t,u)=>{const a=[],o=Array.isArray(s)?"array":typeof s;r.rules.required(e,s,t,a,u,o),i(a)};

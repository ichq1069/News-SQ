"use strict";exports.baseFindIndex=function(t,e,n,r=!1){const s=t.length;let i=n+(r?1:-1);for(;r?i--:++i<s;)if(e(t[i],i,t))return i;return-1};

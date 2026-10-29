"use strict";exports.baseSlice=function(t,e,r){let n=-1,o=t.length;e<0&&(e=-e>o?0:o+e),(r=r>o?o:r)<0&&(r+=o),o=e>r?0:r-e>>>0,e>>>=0;const s=Array.from({length:o});for(;++n<o;)s[n]=t[n+e];return s};

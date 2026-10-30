const theme = require('../utils/theme')

const DEFAULT_TABS = [
  { type: 'home', page_path: 'pages/index/index', text: '首页', icon: 'home', visible: true },
  { type: 'mine', page_path: 'pages/mine/mine', text: '我的', icon: 'user', visible: true }
]

const ICON_DATA = {
  home: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAxUlEQVR42u2XMRKEMAwDiYan+ln5K9fSwECw5BxoGzqsTTSBLIsxxphZ6b1v+yeDxg6/JyLS50EVnrUTUIVnSaCiNpkSUIRnSkC18iwJKE8bhgRU4VkSUIZnSEAdPlsCFeEzJVAVPksCleEzJFAd/qkEZgj/RAKzhB+VaHd2ICIa83JyNOds0XB1RdgrPzoXo9uqlDhjZQ/IughJr5RK/l5gzX7hlSpkVs8Vel2FjqrC+gC6Qhb4usDt81j1N+oKGWOM+QQ/jYGfGdQGYUQAAAAASUVORK5CYII=',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAwklEQVR42u2XQRKAIAwDbYb/fxmvetBRbFLU7MWbzUIGZVmMMcbMSu+9b58Mgh1+NywifR5U4Vk7AVV4lgQqapMpAUV4pgRUK8+SgPK0YUhAFZ4lAWV4hgTU4bMlUBE+UwJV4bMkUBk+QwLV4Z9KYIbwTyQwS/hRibizAxERzMvJ0ZyzRcPVFWGv/OhcjG6rUuKMxh6QdRGSXimVvF6gZb/wShUyq+cKfa5CR1VhfQBdIQv8XeD2eaz6G3WFjDHG/IIV1UigQh7PsNIAAAAASUVORK5CYII='
  },
  user: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAzElEQVR42u2YUQ7AIAhDB2f1WN51+12MiUwKmtn3aZxrYUjYdRFCyEok6uBa692ulVJkewM94ZFGNFv8l32pGWhF9aJs2bMkA1Zh7ToiE4qugVFU0YWsyOhbxb33ebMAz0A2NEADqw3MFORM4adlYGQC2YVhBqwNKqITS2b0Ixoa9BOaaWTHzwOEnD5SSpboKDOySjjKiKCFW4R4n3cZQN/v3vPE8zJkMc6erTuI9/yx0B3Ee0xo1m0Rdf7/R0rk+BcxpnKoJ4QQQoiDB7zmhoxAwGbBAAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAyUlEQVR42u2YUQ6AMAhDV+5/5/lr1EQchS2u79PMrQUZwdaEEGImyNq4995vhwFY3sCT8EwjVi3+y7rSDFxFPUXZs2ZKBrzCrs8ZmTB6Ub1ElV3Ixoy+V9x5XTQL9AxUIwMyMNvASEGOFH5ZBt5MMLswzYC3QWV0YlRGP6OhUT+hkUa2/TwgxO4jJapEZ5nBLOEsI2AL9wiJvh8ywL7fo/shchizGEf3thXER/5Y2AriIyas6rbI2v//IyVz/MsYUzXUCyGEECLAAa15hDq1GgCsAAAAAElFTkSuQmCC'
  },
  grid: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAaklEQVR42u3YwQmAQAxE0VUsNWWlV61AD0ZWI+9fAwM/uQwZAwDeZDkbZOZ+NzQipuWu3S+wVbZZ2e5Tue0vQIAAAQIECPy7SlTK14zc9hcAAJTwlfh8lfCV0EYJECBAgACBQpXwlQCAKw4shCuPmDObqwAAAABJRU5ErkJggg==',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAaElEQVR42u3YQQqAMAxE0Ua8/5XTE+jCSGvk/W1g4CebIWMAwE7iapCZ+Tg0Ylnu0f0CZ2Wble2+ldv+AgQIECBAgMC/q0SlfK3IbX8BAEAJX4nPVwlfCW2UAAECBAgQKFQJXwkAuGMCCfYwMySst2EAAAAASUVORK5CYII='
  },
  star: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA90lEQVR42u1YQQ7EIAgspE/lWf5192TSbDRtYMC6mbm1DQjDCNrjIAiC+Gu01j6Z/nV3grSC/cwqsAKrtF9egayEdGf2y/dARmKaHaSZybYVyA4ensATiaBlpBXsZ1biRDNlZjKz7d88vmckaIZ+R7Zofx3yps7iWUc9DGT0cy9J6i0jMolIhSW6WERSCF+ygrUVE3saRERKUftQBUZMPmXRY8MbGfLghtS7ouSzysf2fyXOqptXf4dul4rU/6gtzp5RiUAG2ewIfQ3yTkbehDRDMmYmvwFlTVroHrgL8iq17efA0j2APAogfZUOsAqfBEEQBPF6fAGplbrV47U1YQAAAABJRU5ErkJggg==',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA8ElEQVR42u1YwQ6FMAiTxv//5XnRFw9bNFCYe2lvuoBQOtjcNkEQhL9Ga61l+sfqBKGC/cwqqAKztF9egayEsDL75XsgIzFkB2lmtmwFsoOnJ/BGImwZoYL9zErsbKbMzEa215rH94gEZOi3Z8v291v7UmfxfAceBjL6uZckeMvITCJSYYt+LCIpsi+bwdqMiT0MIiKlqH2oAj0m37LosdGNjHlwY+odLPnM8rH8X4m96uZ1vWO3SzD132uLo2dWIpRBNjpC34N8kpE3IWRIxk5UTFrqHngK8i615efA1D3APAowfZUOsAqfgiAIgvB5HDhYxB2z4TlSAAAAAElFTkSuQmCC'
  },
  heart: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA3UlEQVR42u2XSw7DIAxEA2flWL5ruooUoSoYz9hppXmrSo3/NpjjEEIIIYQQQgghQrTVB2Z2Xr/HGM2r+C6Hyj/J9X+vwFYA37KawY6dZQBz+bzKZzlv+8z6V3I9O0PZenskmxFnIs557HZ2tszsjP6XcowyspiV/e0AkCFGZWkBrBzxGEfl4QAix12WDtpNvNvnrKM4HADS4+ieRKtAJAim85QWQowz5Ckz4N2XGENbtk4zVonSAJ7mgd33aRXwOsVyHrrIqm7a12bgJ5+UaCuxs1/2tq16SwshRD0fZBKWvxRM5T0AAAAASUVORK5CYII=',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA10lEQVR42u2XSw6AMAhEbe9/Z9wYYxpjKTOgJvO2yh9Ku21CCCGEEEIIIUSINvvBzOz8ubXmVXyVQ+Wf5PrfK7AUwF1WM1ixMw1gLJ9X+SjnbZ9R/0yuZ2coW2+PZDPiTMQ5j93OzpYdRL6lHKOMLGZlfzkAZIhRWVoAM0c8xlF5OIDIcZelg7aJV/ucdRSHA0B6HL0n0SoQCYLpPKWFEOMMecoMeO9LjKEtu04zrhKlATzNA7vv0yrgXv8k56FFVrVpX5uBTz4p0VZiZ7/sbVv1lhZCiHp2ndWgBwgT5LcAAAAASUVORK5CYII='
  },
  bell: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAzklEQVR42u1ZQQ6AIAzDxafyLP6qJxNDFBHWzZn2ZCLCurUMNSWCIAhPLMjJSynbcZ1zhqwl0StAAr/0wFn7NbS9sFgFjiIiHsGPjIdW4CqYqwz3jjMlUAfVE9DIMxACs41Ko9GJleZR86mYeDR7GjuReEjnjsRIFXiUCEcAcUSekRElFIqA9t6vsY5o6Nazl9ADJEACJEACJBAar1/APdDq0pTQ5yWkdapE/R8I/3F3tTLfFzaD7uzfBdu6x0ZGPEgFIR+4iS2MG74PhMcOGP53WnI7NuwAAAAASUVORK5CYII=',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAy0lEQVR42u1ZQQ6AIAyTxf9/GW/GKCDCujHTXlXWQstQt40gCMITCTl4zjmfhVKC1JLoK0ABv8zA1fuPgspZSFbEUULEg/zI/dAVKJEpzXDvfaYC7qR6CI08AxEw26g0Gp1YeR41nkqIR2dPYycSD+vURIysAo8S4QQgjsgzNqKFQgnQ3vs16oiGbz17CTNAARRAARRAAaHx+QXchWSjS9NCy1tI61SJ+j8Q/uPubhW+FTaD7tmvkW1dYyMjXqyCsA88xBbBDd8HwuMAbmeEHQ2qiPgAAAAASUVORK5CYII='
  },
  gift: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAbElEQVR42u3YyQ2AIBBAUTCWSlnTKzbgYciYGPT9K0v4sx1oDQAAAMtExIyImVlf2bvKsXsgeybSbz9yjNE/m4HtBc4nUlkps+qdekAPEDCFcgOgclYJESBAgAABAgQIECBA4A6/EkoIwL+5AFYpMtbMjDzNAAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAbUlEQVR42u3YSw7AIAgAUWl6/yu3my67gKBpbN5s/YRRMMExAAAAUOZ6yIxX5lY5dj/IyJz050FGxG9vYHuBc8ZVdtKsu6caUAMEvEK5B6CzVgoRIECAAAECBAgQIEDgtUeZ1VgsDdKvBACs4gbhrDweYGhC5QAAAABJRU5ErkJggg=='
  },
  search: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAABBUlEQVR42u2ZWw4DIQhFHdKluiz2Ov1omjSNziiXV1Pur0o4YCk4rZVKpVLpn3WgBpj5nK313o+0AFeOe4KQtfOS/WYZmDkyivDOXkQP5PCVM+81y+hvZeDTEUkU0fPQb0A7ipr2SPPaRFQiiqogWnbJM4oWWaD24yqAAvAEQCuHRUW7BbCq31p2ySuKVv8n5BktC3tQO73iiOSMWxVi5nN2Ne7WQkdKiQOj+UAjG+Rxh2fDjUYm3F8lRvuRTJg/e6xCSyFCWomdR4C0vZAWRGgzpwER3o2iECnaaQQizTwghUg10Egg0k1kuxApR8odiLQz8SpE6qH+G8Lji49b71QqlV56AvZTomDM+n1/AAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA/UlEQVR42u2Z3Q7CMAiFW+L7vzJeqIkx7Sz/GM+5XUv4oGPQjQFBEAT9s6bVADPz1vicsy3AleOZIBTtvGZ9WAZ2jqwiLFlr0c1Ef+HM61lk9EUZeHdEE0XrftM74B1FT3vkeWwqKhFVVRAvu5QZxYgs0PhxAQAAmQDWyhFR0b4CRNVvL7uUFcWo7wllRivCnqmdPnFEsyetCvFTmmelI6XGgdV84JENyjjDu+HGIxPptxKr9ZZMhF97nEJrIUpaCcklQNteyAuitJnzgCjvRq0QLdppC0SbeUAL0Wqg0UC0m8ikEC1HSglE25n4FKL1UP8JkfHHJ613giDooTsohKgtvKwUXAAAAABJRU5ErkJggg=='
  },
  fire: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA3klEQVR42u2YsQKAIAhEk2/1s/zXmtoaFO7I4phqCMR3knAcMllta0znY4zzfu69U2JZxuKf3rdPIMssUzoMCiIws/tMCiIwWzZZFERg5afFoGBZi2clIQl57jtICrUJRG6bKAp1CSDu+ggKNQkgO60ohdpVCNXnRvxYRD4ZvbQk9NsE0HMerz/bSf+eODoDn0yANef0+LXd9L8aT2fgcwmw9O/1bzvqfyVuDQmxZ/yRZkkt5Zu9wFIC7OrjjWeZu8Xw1xCBInSi/hp6t2aCR78PJ8CQkZdie1O/iOJwAYZgnnMbWfqJAAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA2klEQVR42u2YwQKAIAhDg///Z7t16qCwkca8dYiFb5JwXVpavZcxg48xxiNkRtHyio9/e94+garlldZhUBCBmd1nUhCB2bLJoiACKz8tBgWv+nhWErJQ5L6DpNCbQOa2iaLQlwDiro+g0JMAstPKUuhdhVB9biaOZ+xT0UvLQr9NAD3nicbznfwf0dEZODIB1pwzEtd38/+qns7AcQmw/B+N7zv6f0W3h4XYM/5Ms6SW8steYCkBdvWJ6nnlbjHiGUIoQycbz9C7NSOefT+dAMNG4enel/5FFIcbA+OkQA+sT9MAAAAASUVORK5CYII='
  },
  diamond: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAABHUlEQVR42u2YUQ7EIAhEdc7qsbzr7u+maVfBGbCJfLd1HgIFSjl27Nixf9Z7/yi/jwjxSghEeV4FgciwUUBALb61VpUQNUr8nfArXBrAyOveZ0NCyCqIHVKIFK+AQLR4ZvzTqpBXzCjJZQC/h616chUCmeIZEMgWvwpRs4WvnofdxFtvA7uJt0JM//J3sDsnorzc6o45YDnXXUZ3maNhjTs1hLXHgid5VBCeBhHeCsCG8Ha3phxQQay05uYyqq5E1u8jsmIo3gfDS14RjAEfrKu2QrC2E2DG6ywEc7WC6KRjvy9fLarbEclWYna5yyjJtBsYQSjE00PoCUIlfnqoZ+YB+08umcieRCrakNePlDKAq7ejtxop4+GxYwn2BUF68mbmRn4TAAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAABGUlEQVR42u2Y0RKFIAhEZf//n72vd5pKwV20GXiu3INAQGtlZWVlb9Z778rvI0O8EgJZnldBIDNsFBBQizczU0JYlvg74Ve4bQAjr0efTQkhryB2SCFTvAIC2eKZ8U+rQlExoySXAfwfturJVQjsFM+AwG7xqxC2W/jqeThNvPc2cJp4L8T0L/8Eu3Mi2sfNTswBz7nhMnrKHA1v3KkhvD0WIsmjgog0iIhWADZEtLt15YAKYqU1d5dRdSXyfh+ZFUPxPhheiopgDPhgXbUXgrWdADNeZyGYqxVkJx37fflqUd2OSLYSs8tdRkmm3cAIQiGeHkJPECrx00M9Mw/Yf3LJRPYkUtGGfH6klAFcvZ291dgyHpaVbbAf8MH4MxUlqkkAAAAASUVORK5CYII='
  },
  bookmark: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA20lEQVR42u2Y0QqEIBRE8+Knzmf5r9tTEOG2hjO3lmYgIgk7R6+BLovjOO9Na+1zdz+F8UEAhQV/ta+4cwQZM1jZ5TQygqzSo83AFTgmPEWgN+LfIHvtM+uHNgMjEgp46hoAUEagmfBUgT1UBrhsEZ9BsuFlAnvY4/1vBDLg5QIZsYAFLGABC1jAAhawgAUs8EyBbW/MPgtKETjCqyRCCT/aPpOaAd57h7VPDiU8gLJdqtkIJfzZM0siMuCVEvRF/Ku22WdENQu89+4jSmhmVJUndrTfZmY/jvPGrH0miM365Qx9AAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA1ElEQVR42u2YUQqAIBBEm8X7X9m+Agkrw5mtaOYnErH3Vg10WRzH+W9qrfXpccD4IACw4O+OFU9WkDGDhb2cRirIWnq0GbgDx4SnCPQqfgTZa5/ZP7QZGJFQwFP3AACMQDPhqQItVAa4bBOfQbLhZQIt7P75GYEMeLlARixgAQtYwAIWsIAFLGABC7xTYDsbs++CUgT28CqJUMKPts+kZID3+rDOyaGERxPVbIQS/uydJREZ8EoJ+ia+WtvsO6KSBd7r+4olNFNV5Y0d7beZOY7j/DErnA2MSNm3FgkAAAAASUVORK5CYII='
  },
  camera: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA5klEQVR42u1XWw7DIAwrUY6aY+Wu7AsJTUyl4LDS2hJfRTTOw4bjIAiCIN6MNHuAu+fZM8xsOA7ZvQLbE1DkYVdaAdF6cAKooF7VQulO2RxpUarQFio0YzTRwqArfxyRCF2ZsfINSURWljtC4TQq+FaW6z3unhGVkMjg3T2X1SKFqAR8BswstQKrSSBbSJDZ722Jet8sGVmpQhFXFF4lHkfgbA7QbizIgEeMbJZQyFWi9oGWN9yuhX4ZlJmlsnrd+m8V+Daos0yjZkFWDnDEIGuUCm37Hlj9itNeZaETkwBBEARBPBAfU+6LoYpogUgAAAAASUVORK5CYII=',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA3UlEQVR42u1XQQ7DMAgriP9/mZ0moSlTs2BY09rXVq0NBifHQRAEQTwZkv2Au3uahMgyD929A9sLMKgff7ACwnpwAShSj7KQXKmaKxblFtpiC2WCpnoxWOePKwphnRV7P0MK0c52V2w4qyI/qnJ8x90d0QmtJO8BI1GITsBnQERkRCyKQFpIkdWftUR8LytGO7dQxRGFR4nbCTibA3QaK5LwSpBlBZUcJWIOjLLhchb6FlASMJvWf+vAZ0CdVRo1C9o5wBWDbFVbaNv7QPctzmY3C5OYAgiCIAjihngBAFGQRX4og5cAAAAASUVORK5CYII='
  },
  photo: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA6klEQVR42u1YWw6DMAxjFkftsXrX8VUJMfpMmjaa/Qeowo7dNHAcBEEQxD/jk3sQY/zuRjaE8MMX3h1wL+Actc4KtSgzQi4i1GLvqpidWrlM96yFiBy4k111bmC0+s9Kp2trIexC7gTkouJyE+8w8A0JeHPB1Tmww4w0ZRMnRyyjhVnkrURAk/zo6SwRrRqhRL5HhNQ5aFU/N1qUSEmdEwuovahE6o38iAho575FRGltrwjMJF8jlVvbc75gNvmWSktEQNpxpF1K+g5odJyV4we0Os7Ws9AOU6dIQG92LcG/0/yoJwiCIFbiAl4eryLN3OzmAAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAA50lEQVR42u1YXQ+EIAyTxv//l7knEnMnX9sYLNe+qSG2axnT6yIIgiD+Gan2IOecjyOb0g9fRHcgvIBbap0XelFmhEJEaMTeXTG7rXJZ7nkLUTnwJLvr3IC0+t+VLtfeQtiFwgmoRSXkJj5h4BMJeHMh1Dlwwoy0ZBMXRzyjhVXkvUTAkrz0dNaINo1QIT8jQuscrKpfGy1apLTOqQX0XtQi9UZeIgLWuR8R0Vo7KwIryfdI1dbOnC9YTX6k0hoR0HYcbZfSvgMWHWfn+AGrjnP0LHTC1KkSMJtdT/DvND/qCYIgiJ34AIgBsEvTjOdVAAAAAElFTkSuQmCC'
  },
  shop: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAn0lEQVR42u2YSQ6AIAwAgfhUnsVf9WoIUZaWgs4cScVOW4zBOQAAS7zWximlM1+LMfrlBUqJa4qE2cm3xE3tQJ5Uqco1MSYdqE0sX5foRJA+A29VlT7IQbL6tcnd40a7IN6B2Wwv4FsPqAVPo8kIbfUv1PPF0d6fEUIAAQQQQAABBBBAAAEEEEAAAQRsOHofXOHG7n8jpHGZZfkegC9wATkgOXeVKL09AAAAAElFTkSuQmCC',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAnUlEQVR42u2YSw6AIAwFKfH+V65bg0RBWwo6b2kqvOmHEFJCCKFIidfCqqqnzURkeoCacU+QPNp8T9zQCpSmalluiQmpQKux8rtFJbL5UN1k1XqQs2X2W80d495WwbwCo7U8gPQOaIjJi9akhZa6Cz05cbzXp4UAAAAAAAAAAAAAAAAAAAAAAACAGG1Pf5zhxe5/LeTxmBW5D0Jf0A6URThOrmpaRgAAAABJRU5ErkJggg=='
  },
  chat: {
    normal: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAj0lEQVR42u2YQQqAMAwEa/CpfVb+aq+iiBLSNMGZq5cdklDc1gAA4M9sTx9U9cgWtvd+yyvVJ1BeYLeOLoq3VWaFEEAAAQQQQAABBBBAAAEEUv9SZmwoWKEsmNuGr2s1u9GYOoGIOka8gl7DRnVJbhM4r1RkESaVw7vfwIoKUiqHdz3isg/ZyvBuhwsAYGYAsUcjVfCNj6cAAAAASUVORK5CYII=',
    active: 'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAi0lEQVR42u2YwQqAQAgFV+n/f9musRGFuK7SzLXLG1SW3hgAAPBn5OmDmVm5sCK3vNp9Au0FDu/osnhbZVYIAQQQQAABBBBAAAEEEECg9C9lxYaCFaqCu234ularG42lE8ioYzQq6Bw2q0sKm8B1pTKLMO0cPvwGdlSQ2jl86BG3fch2hg87XAAANydVRBxfSlLjkAAAAABJRU5ErkJggg=='
  }
}

function iconDataUri(name, color) {
  const key = color === '#ffffff' ? 'active' : 'normal'
  const data = (ICON_DATA[name] && ICON_DATA[name][key]) || (ICON_DATA.grid && ICON_DATA.grid[key])
  return 'data:image/png;base64,' + data
}

Component({
  data: {
    list: DEFAULT_TABS.map(function (tab) {
      return Object.assign({}, tab, {
        iconUri: iconDataUri(tab.icon, '#9c9c9c'),
        iconActiveUri: iconDataUri(tab.icon, '#ffffff')
      })
    }),
    selected: 0,
    theme: 'light'
  },
  attached() {
    this.setData({ theme: theme.resolve(theme.readMode()) })
    this.syncTabs()
    this.syncSelected()
    if (typeof wx !== 'undefined' && wx.nextTick) {
      wx.nextTick(() => this.syncSelected())
    }
    setTimeout(() => this.syncSelected(), 120)
  },
  pageLifetimes: {
    show() {
      this.setData({ theme: theme.resolve(theme.readMode()) })
      this.syncTabs()
      this.syncSelected()
      if (typeof wx !== 'undefined' && wx.nextTick) {
        wx.nextTick(() => this.syncSelected())
      } else {
        setTimeout(() => this.syncSelected(), 80)
      }
    }
  },
  methods: {
    syncTabs() {
      const app = getApp()
      const tabs = (app && app.globalData && app.globalData.tabBarTabs) || null
      let source = DEFAULT_TABS
      if (Array.isArray(tabs) && tabs.length >= 2) {
        const visible = tabs.filter(function (tab) { return tab && tab.visible !== false })
        if (visible.length >= 2) source = visible
      }
      const isDark = this.data.theme === 'dark'
      const normalColor = isDark ? '#8e8e93' : '#9c9c9c'
      const activeColor = '#ffffff'
      const list = source.map(function (tab) {
        const iconUri = tab.icon_url
          ? tab.icon_url
          : iconDataUri(tab.icon || tab.type, normalColor)
        const iconActiveUri = tab.icon_active_url
          ? tab.icon_active_url
          : iconDataUri(tab.icon || tab.type, activeColor)
        return Object.assign({}, tab, { iconUri: iconUri, iconActiveUri: iconActiveUri })
      })
      this.setData({ list: list })
    },
    syncSelected() {
      const pages = getCurrentPages()
      if (!pages.length) return
      const route = pages[pages.length - 1].route
      const list = this.data.list
      let index = -1
      for (let i = 0; i < list.length; i += 1) {
        if (list[i].page_path === route) { index = i; break }
      }
      if (index < 0) {
        for (let i = 0; i < list.length; i += 1) {
          const path = String(list[i].page_path || '')
          if (path && route.indexOf(path) === 0) { index = i; break }
        }
      }
      if (index >= 0 && index !== this.data.selected) {
        this.setData({ selected: index })
      }
    },
    onTap(e) {
      const index = Number(e.currentTarget.dataset.index)
      const tab = this.data.list[index]
      if (!tab || index === this.data.selected) return
      this.setData({ selected: index })
      wx.switchTab({ url: '/' + tab.page_path })
    }
  }
})

set -l color00 '#120a24'
set -l color01 '#24163f'
set -l color02 '#3a2466'
set -l color03 '#6a5a92'
set -l color04 '#b79cff'
set -l color05 '#fff1e6'
set -l color06 '#00f0ff'
set -l color07 '#ffffff'
set -l color08 '#ff5e5b'
set -l color09 '#ffa36c'
set -l color0A '#ffd36e'
set -l color0B '#7ee0a5'
set -l color0C '#00f0ff'
set -l color0D '#7aa2ff'
set -l color0E '#ff3e8a'
set -l color0F '#8a5cff'

set -l FZF_NON_COLOR_OPTS

for arg in (echo $FZF_DEFAULT_OPTS | tr " " "\n")
    if not string match -q -- "--color*" $arg
        set -a FZF_NON_COLOR_OPTS $arg
    end
end

set -Ux FZF_DEFAULT_OPTS "$FZF_NON_COLOR_OPTS"" --color=bg:$color00,bg+:$color02,fg:$color05,fg+:$color07,hl:$color06,hl+:$color0E,info:$color09,prompt:$color06,pointer:$color0E,marker:$color0B,spinner:$color0F,header:$color04,border:$color0F"

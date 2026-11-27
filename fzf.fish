set -l color00 '#120a24'
set -l color01 '#ff5e5b'
set -l color02 '#7ee0a5'
set -l color03 '#ffffff'
set -l color04 '#00f0ff'
set -l color05 '#00f0ff'
set -l color06 '#00f0ff'
set -l color07 '#00f0ff'
set -l color08 '#6a5a92'
set -l color09 '#ff5e5b'
set -l color0A '#7ee0a5'
set -l color0B '#ffffff'
set -l color0C '#00f0ff'
set -l color0D '#00f0ff'
set -l color0E '#00f0ff'
set -l color0F '#fff1e6'

set -l FZF_NON_COLOR_OPTS

for arg in (echo $FZF_DEFAULT_OPTS | tr " " "\n")
    if not string match -q -- "--color*" $arg
        set -a FZF_NON_COLOR_OPTS $arg
    end
end

set -Ux FZF_DEFAULT_OPTS "$FZF_NON_COLOR_OPTS"" --color=bg+:$color00,bg:$color00,spinner:$color0E,hl:$color0D"" --color=fg:$color07,header:$color0D,info:$color0A,pointer:$color0E"" --color=marker:$color0E,fg+:$color06,prompt:$color0A,hl+:$color0D"

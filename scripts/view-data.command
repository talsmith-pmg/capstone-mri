#!/bin/zsh
project_dir="${0:A:h:h}"
source "$project_dir/scripts/activate-fsl.sh" || exit 1
if (( $# == 0 )); then
  image="$project_dir/inputs/Mono20221220_Dec_78dir/b0_Mono20221220_gslider_78dir_dwi.nii.gz"
  if [[ -f "$image" ]]; then
    exec "$FSLDIR/bin/pythonw" -I -c 'import sys; from fsleyes.main import main; main(sys.argv[1:])' "$image"
  fi
fi
exec "$FSLDIR/bin/pythonw" -I -c 'import sys; from fsleyes.main import main; main(sys.argv[1:])' "$@"

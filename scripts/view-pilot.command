#!/bin/zsh
scripts_dir="${0:A:h}"
project_dir="${scripts_dir:h}"
exec "$project_dir/scripts/view-data.command" --scene 3d \
  "$project_dir/inputs/Mono20221220_Dec_78dir/b0_Mono20221220_gslider_78dir_dwi.nii.gz" \
  "$project_dir/outputs/tractography/pilot_22544500/pilot.trk" --lineWidth 3

#!/bin/bash
#SBATCH --job-name=eddy_for_laval
#SBATCH --account=def-amirs # adjust this to match the accounting group you are using to submit jobs
#SBATCH --time=3:59:00         # adjust this to match the walltime of your job
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gpus=a100:1
#SBATCH --mem-per-cpu=16G             # adjust this according to the memory requirement per node you need
#SBATCH --mail-user=sethu.boopathyjegathambal@mcgill.ca # adjust this to match your email address
#SBATCH --mail-type=ALL

module load StdEnv/2020  gcc/9.3.0  cuda/11.0 fsl/6.0.4

# Convert to nii
#mkdir dcm2niix; for folder in LavalCelery/*; do  echo $folder; dcm2niix -o ./dcm2niix $folder/*; done

# Do topup


# Using Ziqi's code but using my code to generate datain.txt from json file

base_dir=`realpath ./dcm2niix`
ap=$base_dir/MR-DWI_i0.9_97dirRL_DWI_i0.9_97dirRL_20260819084013_2.nii
pa=$base_dir/MR-DWI_i0.9_97dirLR_DWI_i0.9_97dirLR_20260819084013_3.nii
matrix=/home/sethu/Desktop/TEMP/PROJECT_LAVAL/distortionCorrection/acqparams.txt
number_of_volume=`fslval $ap dim4`


# Use my code to generate the datain.txt file

#distCorr_topup "$ap" "$ap" "$pa" "" "" "" "0" "$ap $pa"



###################################TOPUP-Prep#########################################################
fslroi $ap  b0_gslider_AP 0 1
fslroi $pa  b0_gslider_PA 0 1
fslmerge -t AP_PA_scan.nii.gz b0_gslider_AP.nii.gz b0_gslider_PA.nii.gz
echo "Topup start"
topup --imain=AP_PA_scan.nii.gz --datain=$matrix --config=b02b0.cnf --out=topup_AP_PA_scan --fout=my_field --iout=my_hifi_b0 --verbose

fslmaths my_hifi_b0 -Tmean my_hifi_b0
fslmaths my_hifi_b0 -mul 0 -add 1 -bin my_hifi_b0_brain_mask.nii.gz
fslmaths my_hifi_b0_brain_mask.nii.gz -mul my_hifi_b0.nii.gz my_hifi_b0_brain.nii.gz

indx=""
for ((i=1; i<=$number_of_volume; i+=1)); do indx="$indx 1"; done
echo $indx > index.txt

echo "Eddy start"
bval=$base_dir/MR-DWI_i0.9_97dirRL_DWI_i0.9_97dirRL_20260819084013_2.bval
bvec=$base_dir/MR-DWI_i0.9_97dirRL_DWI_i0.9_97dirRL_20260819084013_2.bvec

#eddy_cuda --imain=$ap --mask=my_hifi_b0_brain_mask.nii.gz --acqp=$matrix --repol --index=index.txt --bvecs=$bvec --bvals=$bval --topup=topup_AP_PA_scan --out=eddy_corrected_data_with_repol -v --cnr_maps --residuals
eddy_cuda9.1 --imain=$ap --mask=my_hifi_b0_brain_mask.nii.gz --acqp=$matrix --repol --index=index.txt --bvecs=$bvec --bvals=$bval --topup=topup_AP_PA_scan --out=eddy_corrected_data_with_repol -v --cnr_maps --residuals
eddy_quad eddy_corrected_data_with_repol -par $matrix -idx index.txt -m my_hifi_b0_brain_mask.nii.gz -b $bval -g eddy_corrected_data_with_repol.eddy_rotated_bvecs -o ./eddy_quad -v

indx=""
for ((i=1; i<=$number_of_volume; i+=1)); do indx="$indx 2"; done
echo $indx > index_pa.txt

echo "Eddy start"
bval=$base_dir/MR-DWI_i0.9_97dirLR_DWI_i0.9_97dirLR_20260819084013_3.bval
bvec=$base_dir/MR-DWI_i0.9_97dirLR_DWI_i0.9_97dirLR_20260819084013_3.bvec

eddy_cuda9.1 --imain=$pa --mask=my_hifi_b0_brain_mask.nii.gz --acqp=$matrix --repol --index=index_pa.txt --bvecs=$bvec --bvals=$bval --topup=topup_AP_PA_scan --out=eddy_corrected_data_with_repol_pa -v --cnr_maps --residuals
eddy_quad eddy_corrected_data_with_repol_pa -par $matrix -idx index_pa.txt -m my_hifi_b0_brain_mask.nii.gz -b $bval -g eddy_corrected_data_with_repol_pa.eddy_rotated_bvecs -o ./eddy_quad -v

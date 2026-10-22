
distCorr_topup (){
fmri="$1"
forwarddir4D="$2"
reversedir4D="$3"
phadirarg="$4"
reg="$5" 
interrunreg="$6"
refframe="$7"
addlfmris="${8-100}"


# If registration to fmri image is required then do registration

if [ "$reg" == "Regfmri2fmap" ]; then

	# Assign variable names to cropped 4D image
	forwarddir=forwardPE.nii.gz
	reversedir=reversePE.nii.gz
	fmri3D=fmri3D.nii.gz

	# Cropping 4D 
	fslroi $forwarddir4D $forwarddir 0 1
	fslroi $reversedir4D $reversedir 0 1
	fslroi $fmri $fmri3D $refframe 1

	# Reg blip forward and reverse images to the fmri image
	flirt -ref $forwarddir -in $fmri -dof 6 -cost corratio -out fmriReg2forwarddir.nii.gz -omat fmriReg2forwarddir.mat

	# Merge the registered forward and reverse blip
	fslmerge -t forRevPE.nii.gz $forwarddir $reversedir

elif [ "$reg" == "Regfmap2fmri" ]; then 
	echo "Registering fmap to fmri."
	# Assign variable names to cropped 4D image
	forwarddir=forwardPE.nii.gz
	reversedir=reversePE.nii.gz
	fmri3D=fmri3D.nii.gz

	# Cropping 4D 
	fslroi $forwarddir4D $forwarddir 0 1
	fslroi $reversedir4D $reversedir 0 1
	fslroi $fmri $fmri3D $refframe 1

	# Reg blip forward and reverse images to the fmri image
	flirt -in $forwarddir -ref $fmri3D -dof 6 -cost corratio -out forwarddir4DReg2fmri.nii.gz -omat forwarddir4DReg2fmri.mat
	flirt -in $reversedir -ref $fmri3D -applyxfm -init forwarddir4DReg2fmri.mat -out reversedir4DReg2fmri.nii.gz -omat reversedir4DReg2fmri.mat

	# Note (important)
	# Forward dir is used to drive the registration. For robustness, we may need to use the direction that matches with the fmri used. 
	# This means we have to check the phase encode directions of the fmri and blips and perform the registration to corresponding images. 
	# if [fmriPhaDir=='y'] then; flirt -in fmri_phaseInY.nii.gz -ref Diffusion_phaseInY.nii.gz; else flirt -in fmri_phaseInY-.nii.gz ref Diffusion_phaseInY-.nii.gz

	# Use the registered images for topup 
	forwarddir=forwarddir4DReg2fmri.nii.gz
	reversedir=reversedir4DReg2fmri.nii.gz
	
	# Merge the registered forward and reverse blip
	fslmerge -t forRevPE.nii.gz $forwarddir $reversedir

else
	# Assign variable names to cropped 4D image
	forwarddir=forwardPE.nii.gz
	reversedir=reversePE.nii.gz
	
	# Cropping 4D 
	fslroi $forwarddir4D $forwarddir 0 -1 0 -1 0 -1 0 1
	fslroi $reversedir4D $reversedir 0 -1 0 -1 0 -1 0 1
	
	fslmerge -t forRevPE.nii.gz $forwarddir $reversedir
fi

# Consider the first 2 frames of the fmri for quick checks of the processesing steps

fslroi $fmri fmri_2frames.nii.gz $refframe 2 

# Extract readout time from json file

base=`echo "${forwarddir4D%.nii*}"`

totalReadOutTime=`grep '"TotalReadoutTime":' ${base}.json|awk -F ':' '{print $2}'| tr -d \"' ',`

echo "TotalReadOutTime:" $totalReadOutTime

echo "Phadirarg" $phadirarg

# Create acqparams txt file

rm acqparams.txt

touch acqparams.txt

for image in $forwarddir4D $reversedir4D 
do
	if [ -n "$phadirarg" ]; then
		echo "phadir is set $phadirarg" 
		if [ "$phadirarg" = "j-j" ] ; then
		    	echo "0 -1 0 $totalReadOutTime">acqparams.txt
			echo "0 1 0 $totalReadOutTime">>acqparams.txt
		elif [ "$phadirarg" = "jj-" ] ; then
		    	echo "0 1 0 $totalReadOutTime">acqparams.txt
			echo "0 -1 0 $totalReadOutTime">>acqparams.txt
		elif [ "$phadirarg" = "i-i" ] ; then
		    	echo "-1 0 0 $totalReadOutTime">acqparams.txt
			echo "1 0 0 $totalReadOutTime">>acqparams.txtt
		elif [ "$phadirarg" = "ii-" ] ; then
		    	echo "1 0 0 $totalReadOutTime">acqparams.txt
			echo "-1 0 0 $totalReadOutTime">>acqparams.txtt
		elif [ "$phadirarg" = "k-k" ] ; then
		    	echo "0 0 -1 $totalReadOutTime">acqparams.txt
			echo "0 0 1 $totalReadOutTime">>acqparams.txtt
		elif [ "$phadirarg" = "kk-" ] ; then
		    	echo "0 0 1 $totalReadOutTime">acqparams.txt
			echo "0 0 -1 $totalReadOutTime">>acqparams.txtt
		else
			echo "Not a valid string."
		fi
	else
		base=`echo "${image%.nii*}"`

		phadir=`grep '"PhaseEncodingDirection":' ${base}.json|awk -F ':' '{print $2}'| tr -d \"' ',`

		echo "Read phase dir from json:$phadir"
		if [ $phadir == j- ]; then
			echo "j-"
		    	echo "0 -1 0 $totalReadOutTime">>acqparams.txt
		elif [ $phadir == j ]; then
			echo "j"
		    	echo "0 1 0 $totalReadOutTime">>acqparams.txt
		elif [ $phadir == i- ]; then
			echo "i-"
		    	echo "-1 0 0 $totalReadOutTime">>acqparams.txt
		elif [ $phadir == i ]; then
			echo "i"
		    	echo "1 0 0 $totalReadOutTime">>acqparams.txt
		elif [ $phadir == k- ]; then
			echo "k-"
		    	echo "0 0 -1 $totalReadOutTime">>acqparams.txt
		elif [ $phadir == k ]; then
			echo "k"
		    	echo "0 0 1 $totalReadOutTime">>acqparams.txt
		else
			echo "Not a valid string."
		fi
	fi
done

echo "Check the written acqparams.txt file"

head acqparams.txt

# Estimate the field using topup

echo "Estimate topup field map"

topup --imain=forRevPE.nii.gz --datain=acqparams.txt --config=b02b0.cnf  --out=topup_forRevPE --fout=topup_fieldHz_forRevPE.nii.gz

# Apply topup to the fmris 

numfmri=0;

echo "List of addition fmris to apply the distortion correction on: " $addfmris

mkdir align2refrun_refframe

for currfmri in $fmri `ls $addlfmris/*.ni*`

do

	echo "Apply topup to " $currfmri

	if [[ $numfmri != 0 && $interrunreg == 1 ]]; then	
	
		# Reading the read out time from the json file
	
		echo "Applying distortion correction to the fmri image"
	
		base=`echo "${currfmri%.nii*}"`
	
		totalReadOutTime=`grep "TotalReadoutTime" ${base}.json|awk -F ':' '{print $2}'| tr -d \,`
		
		# Get phase encoding direction in the current image

		phadir=`grep '"PhaseEncodingDirection":' ${base}.json|awk -F ':' '{print $2}'| tr -d \"' ',`

		echo "Read phase dir from json of the current fmri file: $phadir"

		if [ $phadir == j- ]; then
			echo "j-"
			phadir=
		    	echo "0 -1 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == j ]; then
			echo "j"
		    	echo "0 1 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == i- ]; then
			echo "i-"
		    	echo "-1 0 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == i ]; then
			echo "i"
		    	echo "1 0 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == k- ]; then
			echo "k-"
		    	echo "0 0 -1 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == k ]; then
			echo "k"
		    	echo "0 0 1 $totalReadOutTime">acqparamsfmri.txt
		else
			echo "Not a valid string."
		fi
	
		# Register to run1
	
		echo "Running inter-run registration"
		
		fslroi $fmri fmri_1frame.nii.gz $refframe 1 
	
		fslroi $currfmri currfmri_1frame.nii.gz 0 1

		base=$(basename $base)	# just get the basename without the path
			
		flirt -in currfmri_1frame.nii.gz -ref fmri_1frame.nii.gz -dof 6 -omat align2refrun_refframe/${base%.nii*}_reg${numfmri}2run1.nii.gz
	
		flirt -in $currfmri -ref fmri_1frame.nii.gz -applyxfm -init align2refrun_refframe/${base%.nii*}_reg${numfmri}2run1.nii.gz -out align2refrun_refframe/${base%.nii*}_reg${numfmri}2run1.nii.gz
	
		currfmri=align2refrun_refframe/${base%.nii*}_reg${numfmri}2run1.nii.gz
		
		# Applytopup	
		
		applytopup --imain=fmri_2frames.nii.gz --inindex=1 --datain=acqparamsfmri.txt --topup=topup_forRevPE --method=jac --out=fmri_2frames_topupDC
		
		applytopup --imain=$currfmri --inindex=1 --datain=acqparamsfmri.txt --topup=topup_forRevPE --method=jac --out=${base}_topupDC
		
		# If moco present Apply the same to motion corrected fmri
	
		# applytopup --imain=$fmri_moco --inindex=1 --datain=acqparamsfmri.txt --topup=topup_forRevPE --method=jac --out=${base}_moco_topupDC
		
	else
	
		# Reading the read out time from the json file
	
		echo "Applying distortion correction to the fmri image in else"
	
		base=`echo "${currfmri%.nii*}"`
		
		totalReadOutTime=`grep "TotalReadoutTime" ${base}.json|awk -F ':' '{print $2}'| tr -d \,`
		
		# Get phase encoding direction in the current image

		phadir=`grep '"PhaseEncodingDirection":' ${base}.json|awk -F ':' '{print $2}'| tr -d \"' ',`

		echo "Read phase dir from json of the current fmri file: $phadir"

		if [ $phadir == j- ]; then
			echo "j-"
			phadir=
		    	echo "0 -1 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == j ]; then
			echo "j"
		    	echo "0 1 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == i- ]; then
			echo "i-"
		    	echo "-1 0 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == i ]; then
			echo "i"
		    	echo "1 0 0 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == k- ]; then
			echo "k-"
		    	echo "0 0 -1 $totalReadOutTime">acqparamsfmri.txt
		elif [ $phadir == k ]; then
			echo "k"
		    	echo "0 0 1 $totalReadOutTime">acqparamsfmri.txt
		else
			echo "Not a valid string."
		fi
	
		base=$(basename $base)	# just get the basename without the path
	
		# Applytopup	
	
		applytopup --imain=fmri_2frames.nii.gz --inindex=1 --datain=acqparamsfmri.txt --topup=topup_forRevPE --method=jac --out=fmri_2frames_topupDC
	
		applytopup --imain=$currfmri --inindex=1 --datain=acqparamsfmri.txt --topup=topup_forRevPE --method=jac --out=${base}_topupDC	

	fi

	numfmri=$((numfmri+1))

	mv ${base}_topupDC.nii.gz ./dc_output/${base}.nii.gz

done

}

#################################################################################################################################################
# Main code																	#
#################################################################################################################################################
# TOPUP DISTORTION CORRECTION

echo "Number of arguements passed = $#"
echo "$0"
fmri="$1" #/media/sethu/STORAGE10TB/MRI_DATA/MRI-3T/PIP-FMRI/PIP-2025-04-09/dcm2niix/Pip_fmri-bold_1.5mm_TE30_TR1333_1_1_8.nii
forwarddir4D="$2"  #/media/sethu/STORAGE10TB/MRI_DATA/MRI-3T/PIP-FMRI/PIP-2025-04-09/dcm2niix/Pip_fmri_field_1.5mm_se_HF_1_1_27.nii
reversedir4D="$3" #/media/sethu/STORAGE10TB/MRI_DATA/MRI-3T/PIP-FMRI/PIP-2025-04-09/dcm2niix/Pip_fmri_field_1.5mm_se_FH_1_1_29.nii
direction="$4"
registerblips2fmri="$5"
fmriinterrunreg="$6"
ref_frame="$7" # Reference frame on the fmri in the first argument. 
additionalfmris="${8-100}"

# Examples for running the distortion correction in this pipeline
#echo "distCorr_topup input_fmri_for_distortion_correction.nii.gz BlipUp(4D) BlipDown(4D) 'PhaseEncodingDirectionPair(dir1-dir2:j-j,jj- or empty string '' to read from json file)' RegisterBlipsToFmri('RegTogether' or empty string to skip)'' additionalfmriToapplyTopup"
#echo "Examples:"
#echo distCorr_topup $fmri $forwarddir4D $reversedir4D "j-j" "RegTogether"
#echo distCorr_topup $fmri $forwarddir4D $reversedir4D "" "RegTogether"
#echo distCorr_topup $fmri $forwarddir4D $reversedir4D "j-j"
#echo "Warning" "Think about Partial fourier and other pitfalls"
#echo distCorr_topup $fmri $forwarddir4D $reversedir4D "" "" "/media/sethu/STORAGE10TB/MRI_DATA/MRI-3T/PIP-FMRI/PIP-2025-04-09/dcm2niix/Pip_fmri-bold_1.5mm_TE30_TR1250_1_1_12.nii /media/sethu/STORAGE10TB/MRI_DATA/MRI-3T/PIP-FMRI/PIP-2025-04-09/dcm2niix/Pip_fmri-bold_1.5mm_TE30_TR1250_1_1_19.nii /media/sethu/STORAGE10TB/MRI_DATA/MRI-3T/PIP-FMRI/PIP-2025-04-09/dcm2niix/Pip_fmri-bold_1.5mm_TE30_TR1250_1_1_24.nii"

mkdir -p distortionCorrection/dc_output/
cd distortionCorrection

distCorr_topup "$fmri" "$forwarddir4D" "$reversedir4D" "$direction" "$registerblips2fmri" "$fmriinterrunreg" "$ref_frame" "$additionalfmris"

cd ..


# References:
# Distortion correction: https://www.fmrib.ox.ac.uk/primers/intro_primer/ExBox19/IntroBox19.html
# Distortion correction: https://www.fmrib.ox.ac.uk/primers/intro_primer/ExBox20/IntroBox20.html
# https://web.mit.edu/fsl_v5.0.10/fsl/doc/wiki/topup(2f)ExampleTopupFollowedByApplytopup.html
# https://fsl.fmrib.ox.ac.uk/fsl/docs/#/diffusion/topup/index
# fmriPrep: https://fmriprep.org/en/stable/installation.html
# https://neurostars.org/t/bold-susceptibility-distortion-correction-sdc-using-spin-echo-fieldmaps-have-to-switch-pe-direction/22527/2
# https://www.cmrr.umn.edu/multiband/Multi-Band_C2P_Instructions_R016a.pdf
# https://www.cmrr.umn.edu/multiband/
# Total Readout Time: https://osf.io/xvguw/wiki/home/


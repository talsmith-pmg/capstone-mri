# Optional viewer runtime only. Run: source scripts/activate-fsl.sh
export FSLDIR="${FSLDIR:-$HOME/fsl}"
if [ ! -f "$FSLDIR/etc/fslconf/fsl.sh" ]; then
  echo "FSL installation is not ready at $FSLDIR" >&2
  return 1
fi
. "$FSLDIR/etc/fslconf/fsl.sh"
export PATH="$FSLDIR/share/fsl/bin:$PATH"

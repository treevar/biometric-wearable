DIR_PREFIX="./dist"
FILES=("/lib" "/main.mpy" "/boot.mpy")

for f in ${FILES[@]}; do
    fullPath="${DIR_PREFIX}${f}"
    mpremote cp -r ${fullPath} :
done
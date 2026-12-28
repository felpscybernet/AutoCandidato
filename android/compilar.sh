#!/bin/bash
# Gera AutoCandidato.apk (sem Gradle): aapt2 + javac + d8 + apksigner. Uso: bash compilar.sh <pasta ferramentas/android> <chave.jks> <senha>
set -e
F="$1"; CHAVE="$2"; SENHA="$3"
export JAVA_HOME="$F/jdk/$(ls "$F/jdk" | head -1)"; export PATH="$JAVA_HOME/bin:$PATH"
BT="$F/sdk/build-tools/34.0.0"; PL="$F/sdk/platforms/android-34/android.jar"
AQUI="$(cd "$(dirname "$0")" && pwd)"; OBJ="$AQUI/_obj"
rm -rf "$OBJ"; mkdir -p "$OBJ/classes" "$OBJ/dex" "$OBJ/gen"
"$BT/aapt2.exe" compile --dir "$AQUI/res" -o "$OBJ/res.zip"
"$BT/aapt2.exe" link -o "$OBJ/base.apk" -I "$PL" --manifest "$AQUI/AndroidManifest.xml" --min-sdk-version 29 --target-sdk-version 34 --java "$OBJ/gen" "$OBJ/res.zip"
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -cp "$PL" -d "$OBJ/classes" "$AQUI"/src/br/autocandidato/celular/*.java "$OBJ"/gen/br/autocandidato/celular/R.java
CL=$(find "$OBJ/classes" -name '*.class')
"$BT/d8.bat" --lib "$PL" --min-api 29 --output "$OBJ/dex" $CL
cp "$OBJ/base.apk" "$OBJ/sem_assinar.apk"
(cd "$OBJ/dex" && jar uf ../sem_assinar.apk classes.dex)
"$BT/zipalign.exe" -f -p 4 "$OBJ/sem_assinar.apk" "$OBJ/alinhado.apk"
"$BT/apksigner.bat" sign --ks "$CHAVE" --ks-pass "pass:$SENHA" --out "$AQUI/AutoCandidato.apk" "$OBJ/alinhado.apk"
"$BT/apksigner.bat" verify "$AQUI/AutoCandidato.apk" && echo "APK pronto: $(wc -c < "$AQUI/AutoCandidato.apk") bytes"
rm -rf "$OBJ" "$AQUI/AutoCandidato.apk.idsig"

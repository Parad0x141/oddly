if(UNIX)
  SET(BINPATH "bin")
elseif(WIN32)
  SET(BINPATH ".")
endif()

if(EMSCRIPTEN)
  add_executable(relive
      Exe.cpp
      OddlyCheats.cpp
      resource.h
      app.ico)
else()
  add_executable(relive WIN32
      Exe.cpp
      resource.rc
      resource.h
      app.ico)
endif()
target_include_directories(relive PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
    $<INSTALL_INTERFACE:include>
    PRIVATE ${CMAKE_BINARY_DIR})
target_compile_features(relive
    PRIVATE cxx_auto_type
    PRIVATE cxx_variadic_templates)
target_compile_definitions(relive PRIVATE "_CRT_SECURE_NO_WARNINGS")
target_link_libraries(relive AliveLibAE AliveLibAO project_warnings)
export(TARGETS relive FILE relive.cmake)
install(TARGETS relive DESTINATION "${BINPATH}")

if (MSVC)
    target_compile_options(relive PRIVATE /W4 /wd4996 /WX /MP)
endif()

if (EMSCRIPTEN)
    # Web build: yield to the browser each frame (SDL3 calls emscripten_sleep in
    # SDL_GL_SwapWindow/SDL_SYS_DelayNS only when asyncify is enabled), mount the
    # MEMFS API + callMain for the JS loader, and keep the runtime alive.
    target_link_options(relive PRIVATE
        "SHELL:-sASYNCIFY"
        "SHELL:-sASYNCIFY_STACK_SIZE=262144"
        "SHELL:-sFORCE_FILESYSTEM=1"
        "SHELL:-sEXPORTED_RUNTIME_METHODS=FS,callMain,ccall,cwrap"
        "SHELL:-sEXPORTED_FUNCTIONS=_main,_Oddly_CheatCount,_Oddly_CheatIdAt,_Oddly_CheatGame,_Oddly_CheatAvailable,_Oddly_CheatActive,_Oddly_CheatToggle"
        "SHELL:-sINVOKE_RUN=0"
        "SHELL:-sALLOW_MEMORY_GROWTH=1"
        "SHELL:-sINITIAL_MEMORY=268435456"
        "SHELL:-sEXIT_RUNTIME=0"
        "SHELL:-sENVIRONMENT=web"
        "SHELL:-sMIN_WEBGL_VERSION=1"
        "SHELL:-sMAX_WEBGL_VERSION=2"
        "SHELL:-sASSERTIONS=0"
    )

    # Copy the loader + wasm next to out/index.html so the self-contained
    # out/ folder always matches the last build (no manual copy step).
    add_custom_command(TARGET relive POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "$<TARGET_FILE_DIR:relive>/relive.js"
            "${CMAKE_SOURCE_DIR}/out/relive.js"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "$<TARGET_FILE_DIR:relive>/relive.wasm"
            "${CMAKE_SOURCE_DIR}/out/relive.wasm"
        COMMENT "Copying relive.js / relive.wasm to out/")
endif()

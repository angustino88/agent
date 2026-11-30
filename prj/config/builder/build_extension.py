from .build_config import BuildConfig
from .extension.setup_file_generator import generate_setup_file


class BuildExtension:
    """
    Extension hook for build process.
    Allows custom actions before and after the main build.
    """

    def __init__(self, app_dir: str, app_name: str, app_version: str, build_args: list[str]):
        self.app_dir = app_dir
        self.app_name = app_name
        self.app_version = app_version
        self.build_args = build_args

    def before(self) -> None:
        """
        Hook for actions to perform before the build.
        Override or extend as needed.
        """
        pass

    def after(self) -> None:
        """
        Hook for actions to perform after the build.
        Generates setup.bat in the bundle directory.
        """
        display_name = getattr(BuildConfig, "APP_DISPLAY_NAME", self.app_name)
        service_name = getattr(BuildConfig, "SERVICE_NAME", None)
        generate_setup_file(
            self.app_name,
            self.app_dir,
            app_display_name=display_name,
            app_version=self.app_version,
            service_name=service_name,
        )
